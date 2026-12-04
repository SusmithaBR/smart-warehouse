"""Extra AI features (not in the original document). Reported separately."""
import math

import pytest

from conftest import sql, scalar, stock


@pytest.mark.tc("TC10.1", "AI endpoints return sensible values", "All 200; values in valid ranges and consistent with DB")
def test_ai_endpoints(client, actual):
    for path in ("summary", "forecast", "stockout-risk", "reorder-suggestions", "supplier-scores", "anomalies"):
        assert client.get(f"/api/ai/{path}").status_code == 200, path

    forecast = client.get("/api/ai/forecast").get_json()
    assert len(forecast) == scalar("SELECT COUNT(*) FROM products")
    assert all(f["daily_rate"] >= 0 and f["forecast_30"] >= 0 for f in forecast)

    risk = client.get("/api/ai/stockout-risk").get_json()
    assert len(risk) == scalar("SELECT COUNT(*) FROM inventory")
    assert {r["risk"] for r in risk} <= {"OUT", "CRITICAL", "WARNING", "HEALTHY", "NO_DEMAND"}
    for r in risk:
        if r["quantity"] == 0:
            assert r["risk"] == "OUT"
        elif r["days_left"] is not None:
            # days_left = stock / rate; the response rounds rate to 0.01 and days_left to 0.1
            lo = r["quantity"] / (r["daily_rate"] + 0.005) - 0.05
            hi = r["quantity"] / max(r["daily_rate"] - 0.005, 1e-9) + 0.05
            assert lo <= r["days_left"] <= hi

    reorder = client.get("/api/ai/reorder-suggestions").get_json()
    assert all(r["needs_reorder"] and r["suggested_qty"] > 0 and r["suggested_qty"] % 10 == 0 for r in reorder)
    assert all(r["quantity"] + r["pending_po"] < r["reorder_point"] + 0.5 for r in reorder)

    scores = client.get("/api/ai/supplier-scores").get_json()
    assert len(scores) == scalar("SELECT COUNT(*) FROM suppliers")
    assert all(0 <= s["score"] <= 100 and s["grade"] in "ABC" for s in scores)

    anomalies = client.get("/api/ai/anomalies").get_json()
    assert anomalies and all(a["anomaly"] and a["quantity"] > a["typical"] * 2 for a in anomalies)

    summary = client.get("/api/ai/summary").get_json()
    assert summary["reorder_count"] == len(reorder) and summary["anomalies"] == len(anomalies)
    actual(f"6 endpoints 200; {len(forecast)} forecasts, {len(risk)} risk rows, {len(reorder)} reorder "
           f"suggestions, {len(scores)} supplier scores 0-100, {len(anomalies)} anomalies (seeded bulk orders)")


@pytest.mark.tc("TC10.2", "Order preview flags an unusual quantity", "anomaly=true for a huge quantity; nothing saved")
def test_preview_anomaly(client, actual):
    pid = sql("SELECT product_id FROM customer_orders GROUP BY product_id ORDER BY COUNT(*) DESC LIMIT 1")[0]["product_id"]
    before = (scalar("SELECT COUNT(*) FROM customer_orders"), scalar("SELECT SUM(quantity) FROM inventory"))
    normal = client.post("/api/orders/preview", json={"product_id": pid, "quantity": 2}).get_json()
    huge = client.post("/api/orders/preview", json={"product_id": pid, "quantity": 200}).get_json()
    assert normal["anomaly"]["anomaly"] is False
    assert huge["anomaly"]["anomaly"] is True
    after = (scalar("SELECT COUNT(*) FROM customer_orders"), scalar("SELECT SUM(quantity) FROM inventory"))
    assert before == after
    actual(f"qty 2 normal; qty 200 flagged: '{huge['anomaly']['message']}'; no rows changed")


@pytest.mark.tc("TC10.3", "Auto-reorder on low stock",
                "With auto-reorder ON, an order dropping stock below the reorder point creates a PENDING PO")
def test_auto_reorder(client, make, actual):
    client.put("/api/ai/settings", json={"auto_reorder": True})
    risk = client.get("/api/ai/stockout-risk").get_json()
    row = max(risk, key=lambda r: r["daily_rate"])          # busiest product/warehouse pair
    pid, wid = row["product_id"], row["warehouse_id"]
    for po in client.get("/api/purchase-orders?status=PENDING").get_json():
        if po["product_id"] == pid and po["warehouse_id"] == wid:
            client.put(f"/api/purchase-orders/{po['order_id']}/status", json={"status": "CANCELLED"})
    sug = client.get(f"/api/ai/reorder-suggestions?product_id={pid}&warehouse_id={wid}").get_json()
    rp = sug["reorder_point"]
    make.set_stock(pid, wid, math.ceil(rp) + 3)
    pos_before = scalar("SELECT COUNT(*) FROM purchase_orders WHERE product_id = ? AND warehouse_id = ? "
                        "AND status = 'PENDING'", (pid, wid))
    cust = make.customer()
    r = make.order(cust["customer_id"], pid, 6, warehouse_id=wid)
    assert r.status_code == 201, r.get_json()
    auto = r.get_json()["auto_purchase_orders"]
    assert stock(pid, wid) < rp
    assert len(auto) == 1
    po = sql("SELECT * FROM purchase_orders WHERE order_id = ?", (auto[0]["order_id"],))[0]
    assert po["status"] == "PENDING" and po["product_id"] == pid and po["warehouse_id"] == wid
    assert po["quantity"] == auto[0]["quantity"] > 0
    assert scalar("SELECT COUNT(*) FROM purchase_orders WHERE product_id = ? AND warehouse_id = ? "
                  "AND status = 'PENDING'", (pid, wid)) == pos_before + 1

    # a second order must not raise a duplicate PO while one is pending
    r2 = make.order(cust["customer_id"], pid, 1, warehouse_id=wid)
    assert r2.status_code == 201 and r2.get_json()["auto_purchase_orders"] == []
    actual(f"reorder point {rp}; stock set to {math.ceil(rp) + 3}, order 6 -> stock {stock(pid, wid) + 1}; "
           f"PENDING PO #{po['order_id']} for {po['quantity']} units created; no duplicate on next order")


@pytest.mark.tc("TC10.4", "Apply reorder suggestions", "Selected suggestions become PENDING purchase orders")
def test_apply_reorders(client, actual):
    sug = client.get("/api/ai/reorder-suggestions").get_json()[:2]
    assert sug, "expected some reorder suggestions in the sample data"
    items = [{k: s[k] for k in ("product_id", "warehouse_id", "supplier_id")} | {"quantity": s["suggested_qty"]}
             for s in sug]
    r = client.post("/api/ai/reorder-suggestions/apply", json={"items": items})
    assert r.status_code == 201
    for created, it in zip(r.get_json()["orders"], items):
        row = sql("SELECT * FROM purchase_orders WHERE order_id = ?", (created["order_id"],))[0]
        assert row["status"] == "PENDING"
        assert {k: row[k] for k in it} == it
    empty = client.post("/api/ai/reorder-suggestions/apply", json={"items": []})
    assert empty.status_code == 400
    after = {(s["product_id"], s["warehouse_id"]) for s in client.get("/api/ai/reorder-suggestions").get_json()}
    assert not ({(i["product_id"], i["warehouse_id"]) for i in items} & after)
    actual(f"{len(items)} PENDING POs created matching the suggestions; they drop off the suggestion list; "
           "empty list -> 400")
