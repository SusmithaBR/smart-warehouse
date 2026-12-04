"""
FR5: Customer order management.
Follows the sequence diagram: check_stock -> update_stock(-qty) -> create_order_record -> confirm.
"""
import threading

import pytest

from conftest import app, sql, scalar, stock


def counts():
    return {t: scalar(f"SELECT COUNT(*) FROM {t}") for t in ("customer_orders", "purchase_orders", "payments")}


@pytest.mark.tc("TC5.1", "Place an order", "201 confirmation; row saved as PLACED with the customer linked")
def test_place_order(client, make, actual):
    p, w, c = make.product(price=20), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    r = make.order(c["customer_id"], p["product_id"], 3)
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["message"].startswith("Order confirmed")
    oid = body["orders"][0]["order_id"]
    row = sql("SELECT * FROM customer_orders WHERE order_id = ?", (oid,))[0]
    assert row["status"] == "PLACED" and row["customer_id"] == c["customer_id"]
    assert row["product_id"] == p["product_id"] and row["quantity"] == 3
    assert body["total_amount"] == 60
    actual(f"201 '{body['message']}', order {oid} PLACED, customer {c['customer_id']} linked, total 60")


@pytest.mark.tc("TC5.2", "Automatic best-warehouse selection",
                "Chosen warehouse can fulfil the full quantity; response explains why")
def test_best_warehouse(client, make, actual):
    p, c = make.product(), make.customer()
    whs = [make.warehouse() for _ in range(3)]
    for w, q in zip(whs, (10, 50, 30)):
        make.set_stock(p["product_id"], w["warehouse_id"], q)
    before = {w["warehouse_id"]: q for w, q in zip(whs, (10, 50, 30))}
    r = make.order(c["customer_id"], p["product_id"], 20)
    assert r.status_code == 201
    body = r.get_json()
    assert body["split"] is False and len(body["orders"]) == 1
    chosen = body["orders"][0]["warehouse_id"]
    assert before[chosen] >= 20
    assert body["ai_reason"] and body["orders"][0]["warehouse_name"] in body["ai_reason"]
    actual(f"stock 10/50/30, order 20 -> warehouse with {before[chosen]} chosen; reason: '{body['ai_reason']}'")


@pytest.mark.tc("TC5.3", "Inventory reduced after an order", "Stock drops by exactly the ordered quantity")
def test_stock_reduced(client, make, actual):
    p, w, c = make.product(), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 37)
    total = scalar("SELECT SUM(quantity) FROM inventory")
    assert make.order(c["customer_id"], p["product_id"], 9).status_code == 201
    assert stock(p["product_id"], w["warehouse_id"]) == 28
    assert scalar("SELECT SUM(quantity) FROM inventory") == total - 9
    actual("37 -> 28 after ordering 9; whole-system total down by exactly 9")


@pytest.mark.tc("TC5.4", "Order split across warehouses",
                "Quantity > any single warehouse but <= total: split, quantities add up, stock reduced correctly")
def test_split_order(client, make, actual):
    p, c = make.product(price=10), make.customer()
    whs = [make.warehouse() for _ in range(3)]
    for w, q in zip(whs, (10, 15, 20)):
        make.set_stock(p["product_id"], w["warehouse_id"], q)
    r = make.order(c["customer_id"], p["product_id"], 40)
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert body["split"] is True
    parts = {o["warehouse_id"]: o["quantity"] for o in body["orders"]}
    assert sum(parts.values()) == 40
    for w, q in zip(whs, (10, 15, 20)):
        wid = w["warehouse_id"]
        assert stock(p["product_id"], wid) == q - parts.get(wid, 0) >= 0
    rows = sql("SELECT quantity, customer_id FROM customer_orders WHERE product_id = ?", (p["product_id"],))
    assert sum(r["quantity"] for r in rows) == 40 and all(r["customer_id"] == c["customer_id"] for r in rows)
    assert body["total_amount"] == 400
    left = [stock(p["product_id"], w["warehouse_id"]) for w in whs]
    actual(f"stock 10/15/20, order 40 -> {len(parts)} order rows {sorted(parts.values())}, stock left {left}, total 400")


@pytest.mark.tc("TC5.5", "Quantity larger than total stock",
                "409; no stock change and no order/PO rows (transaction rolled back)")
def test_insufficient_stock(client, make, actual):
    p, c = make.product(), make.customer()
    a, b = make.warehouse(), make.warehouse()
    make.set_stock(p["product_id"], a["warehouse_id"], 6)
    make.set_stock(p["product_id"], b["warehouse_id"], 4)
    inv_before, rows_before = sql("SELECT inventory_id, quantity FROM inventory"), counts()
    r = make.order(c["customer_id"], p["product_id"], 11)
    assert r.status_code == 409
    assert sql("SELECT inventory_id, quantity FROM inventory") == inv_before
    assert counts() == rows_before
    manual = make.order(c["customer_id"], p["product_id"], 5, warehouse_id=b["warehouse_id"])
    assert manual.status_code == 409 and stock(p["product_id"], b["warehouse_id"]) == 4
    actual(f"11 of 10 -> 409 '{r.get_json()['error']}'; inventory and order/PO/payment counts unchanged; "
           f"manual warehouse with too little -> 409")


@pytest.mark.tc("TC5.6", "Track order status", "PLACED->SHIPPED->DELIVERED works; invalid jumps 409")
def test_status_flow(client, make, actual):
    p, w, c = make.product(), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    oid = make.order(c["customer_id"], p["product_id"], 1).get_json()["orders"][0]["order_id"]
    status = lambda: scalar("SELECT status FROM customer_orders WHERE order_id = ?", (oid,))  # noqa: E731
    back_to_placed = client.put(f"/api/orders/{oid}/status", json={"status": "PLACED"})
    assert back_to_placed.status_code == 409
    assert client.put(f"/api/orders/{oid}/status", json={"status": "SHIPPED"}).status_code == 200
    assert status() == "SHIPPED"
    assert client.put(f"/api/orders/{oid}/status", json={"status": "DELIVERED"}).status_code == 200
    assert status() == "DELIVERED"
    bad = client.put(f"/api/orders/{oid}/status", json={"status": "SHIPPED"})
    assert bad.status_code == 409 and status() == "DELIVERED"
    junk = client.put(f"/api/orders/{oid}/status", json={"status": "LOST"})
    assert junk.status_code == 400
    track = client.get(f"/api/orders/{oid}").get_json()
    assert track["status"] == "DELIVERED" and "payments" in track
    actual(f"PLACED->SHIPPED->DELIVERED saved; DELIVERED->SHIPPED 409 '{bad.get_json()['error']}'; "
           "PLACED->PLACED 409; unknown status 400")


@pytest.mark.tc("TC5.7", "Cancel an order", "Cancelling PLACED returns stock; cancelling SHIPPED 409")
def test_cancel(client, make, actual):
    p, w, c = make.product(), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    oid = make.order(c["customer_id"], p["product_id"], 4).get_json()["orders"][0]["order_id"]
    assert stock(p["product_id"], w["warehouse_id"]) == 6
    assert client.post(f"/api/orders/{oid}/cancel").status_code == 200
    assert stock(p["product_id"], w["warehouse_id"]) == 10
    assert scalar("SELECT status FROM customer_orders WHERE order_id = ?", (oid,)) == "CANCELLED"
    twice = client.post(f"/api/orders/{oid}/cancel")
    assert twice.status_code == 409 and stock(p["product_id"], w["warehouse_id"]) == 10

    oid2 = make.order(c["customer_id"], p["product_id"], 2).get_json()["orders"][0]["order_id"]
    client.put(f"/api/orders/{oid2}/status", json={"status": "SHIPPED"})
    r = client.post(f"/api/orders/{oid2}/cancel")
    assert r.status_code == 409 and stock(p["product_id"], w["warehouse_id"]) == 8
    actual("10 -> 6 -> back to 10 on cancel; second cancel 409 (no double restock); cancel SHIPPED 409, stock 8")


@pytest.mark.tc("TC5.8", "Concurrency: simultaneous orders for the last units",
                "Stock never below 0; successful orders = units available; no server errors")
def test_concurrent_orders(make, actual):
    p, w, c = make.product(), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 5)
    results, barrier = [], threading.Barrier(12)

    def buy():
        cl = app.test_client()
        barrier.wait()
        r = cl.post("/api/orders", json={"customer_id": c["customer_id"], "product_id": p["product_id"], "quantity": 1})
        results.append(r.status_code)

    threads = [threading.Thread(target=buy) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    ok = results.count(201)
    left = stock(p["product_id"], w["warehouse_id"])
    placed = scalar("SELECT COALESCE(SUM(quantity),0) FROM customer_orders WHERE product_id = ?", (p["product_id"],))
    statuses = {s: results.count(s) for s in set(results)}
    actual(f"12 buyers for 5 units -> statuses {statuses}, stock left {left}, units ordered {placed}")
    assert left >= 0
    assert ok == placed == 5 - left
    assert ok == 5, "every unit should sell when 12 buyers compete for 5"
    assert all(s in (201, 409) for s in results), "server errors under concurrent load"
