"""FR6: Reports and analytics. Every figure is recomputed straight from the tables and compared."""
from datetime import datetime, timedelta

import pytest

from conftest import sql, scalar


@pytest.mark.tc("TC6.1", "Top-selling products", "Units, revenue and order counts equal a direct DB calculation, sorted")
def test_top_products(client, actual):
    api = client.get("/api/reports/top-products?limit=100").get_json()
    db = {r["product_id"]: r for r in sql("""
        SELECT o.product_id, SUM(o.quantity) AS units, SUM(o.quantity * p.price) AS revenue, COUNT(*) AS n
        FROM customer_orders o JOIN products p ON p.product_id = o.product_id
        WHERE o.status <> 'CANCELLED' GROUP BY o.product_id""")}
    assert len(api) == len(db)
    for r in api:
        d = db[r["product_id"]]
        assert r["units_sold"] == d["units"] and r["orders"] == d["n"]
        assert float(r["revenue"]) == pytest.approx(float(d["revenue"]))
    units = [r["units_sold"] for r in api]
    assert units == sorted(units, reverse=True)
    top5 = client.get("/api/reports/top-products?limit=5").get_json()
    assert [r["product_id"] for r in top5] == [r["product_id"] for r in api[:5]]
    actual(f"{len(api)} products, all match DB; #1 {api[0]['name']} with {api[0]['units_sold']} units; limit works")


@pytest.mark.tc("TC6.2", "Supplier performance", "Completed / pending / cancelled counts equal purchase_orders")
def test_supplier_performance(client, actual):
    api = client.get("/api/reports/supplier-performance").get_json()
    assert len(api) == scalar("SELECT COUNT(*) FROM suppliers")
    for r in api:
        sid = r["supplier_id"]
        for status, key in (("COMPLETED", "completed"), ("PENDING", "pending"), ("CANCELLED", "cancelled")):
            n = scalar("SELECT COUNT(*) FROM purchase_orders WHERE supplier_id = ? AND status = ?", (sid, status))
            assert (r[key] or 0) == n, f"supplier {sid} {key}"
        assert r["total_orders"] == scalar("SELECT COUNT(*) FROM purchase_orders WHERE supplier_id = ?", (sid,))
    actual(f"{len(api)} suppliers; completed/pending/cancelled/total all match DB")


@pytest.mark.tc("TC6.3", "Warehouse efficiency", "Orders handled/delivered and stock on hand equal the DB")
def test_warehouse_efficiency(client, actual):
    api = client.get("/api/reports/warehouse-efficiency").get_json()
    assert len(api) == scalar("SELECT COUNT(*) FROM warehouses")
    for r in api:
        wid = r["warehouse_id"]
        assert r["orders_handled"] == scalar(
            "SELECT COUNT(*) FROM customer_orders WHERE warehouse_id = ? AND status <> 'CANCELLED'", (wid,))
        assert r["orders_delivered"] == scalar(
            "SELECT COUNT(*) FROM customer_orders WHERE warehouse_id = ? AND status = 'DELIVERED'", (wid,))
        assert r["stock_on_hand"] == scalar(
            "SELECT COALESCE(SUM(quantity),0) FROM inventory WHERE warehouse_id = ?", (wid,))
    actual(f"{len(api)} warehouses; handled, delivered, stock on hand all match DB")


@pytest.mark.tc("TC6.4", "Stock summary and sales trend", "Totals equal the DB")
def test_stock_summary_and_trend(client, actual):
    summary = client.get("/api/reports/stock-summary").get_json()
    db = {r["product_id"]: r["s"] for r in
          sql("SELECT product_id, COALESCE(SUM(quantity),0) AS s FROM inventory GROUP BY product_id")}
    assert len(summary) == scalar("SELECT COUNT(*) FROM products")
    for r in summary:
        assert r["total_stock"] == db.get(r["product_id"], 0)
        assert r["level"] == ("OUT" if r["total_stock"] == 0 else "LOW" if r["total_stock"] < 20 else "OK")
    assert sum(r["total_stock"] for r in summary) == scalar("SELECT SUM(quantity) FROM inventory")

    trend = client.get("/api/reports/sales-trend?days=30").get_json()
    assert len(trend) == 30
    start = (datetime.now() - timedelta(days=29)).date().isoformat()
    units = scalar("SELECT COALESCE(SUM(quantity),0) FROM customer_orders WHERE status <> 'CANCELLED' "
                   "AND order_date >= ?", (start,))
    n = scalar("SELECT COUNT(*) FROM customer_orders WHERE status <> 'CANCELLED' AND order_date >= ?", (start,))
    assert sum(d["units"] for d in trend) == units and sum(d["orders"] for d in trend) == n
    actual(f"stock summary total {sum(r['total_stock'] for r in summary)} = DB; "
           f"30-day trend {units} units / {n} orders = DB")
