"""FR3: Inventory management (update quantities, low-stock alerts, real-time view)."""
import pytest

from conftest import sql, scalar, stock


@pytest.mark.tc("TC3.1", "Update an inventory quantity", "New quantity saved; negative quantity 400 and unchanged")
def test_update_quantity(client, make, actual):
    p, wh = make.product(), make.warehouse()
    inv = make.set_stock(p["product_id"], wh["warehouse_id"], 10)
    r = client.put(f"/api/inventory/{inv['inventory_id']}", json={"quantity": 42})
    assert r.status_code == 200 and stock(p["product_id"], wh["warehouse_id"]) == 42
    neg = client.put(f"/api/inventory/{inv['inventory_id']}", json={"quantity": -3})
    assert neg.status_code == 400 and stock(p["product_id"], wh["warehouse_id"]) == 42
    actual(f"10 -> 42 saved; -3 -> 400 '{neg.get_json()['error']}', still 42")


@pytest.mark.tc("TC3.2", "Low-stock alerts", "Only items below threshold returned; threshold changes the result")
def test_low_stock(client, make, actual):
    p, wh = make.product(), make.warehouse()
    make.set_stock(p["product_id"], wh["warehouse_id"], 5)
    counts = {}
    for t in (3, 6, 20, 50):
        rows = client.get(f"/api/inventory/low-stock?threshold={t}").get_json()
        assert all(r["quantity"] < t for r in rows)
        assert len(rows) == scalar("SELECT COUNT(*) FROM inventory WHERE quantity < ?", (t,))
        ids = {(r["product_id"], r["warehouse_id"]) for r in rows}
        assert ((p["product_id"], wh["warehouse_id"]) in ids) == (5 < t)
        counts[t] = len(rows)
    default = client.get("/api/inventory/low-stock").get_json()
    assert len(default) == counts[20]
    assert counts[3] <= counts[6] <= counts[20] <= counts[50]
    actual(f"alert counts by threshold {counts} all match DB; test item (qty 5) appears only when threshold > 5")


@pytest.mark.tc("TC3.3", "Real-time inventory across all warehouses",
                "GET /api/inventory equals the inventory table after each operation")
def test_realtime_view(client, make, actual):
    def snapshot_matches():
        api = {r["inventory_id"]: r["quantity"] for r in client.get("/api/inventory").get_json()}
        db = {r["inventory_id"]: r["quantity"] for r in sql("SELECT inventory_id, quantity FROM inventory")}
        return api == db

    p, a, b, cust = make.product(), make.warehouse(), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], a["warehouse_id"], 20)
    assert snapshot_matches()
    assert make.order(cust["customer_id"], p["product_id"], 4).status_code == 201
    assert snapshot_matches()
    client.post("/api/inventory/transfer", json={"product_id": p["product_id"], "quantity": 5,
                                                 "from_warehouse_id": a["warehouse_id"],
                                                 "to_warehouse_id": b["warehouse_id"]})
    assert snapshot_matches()
    rows = client.get(f"/api/inventory?product_id={p['product_id']}").get_json()
    assert sorted(r["quantity"] for r in rows) == [5, 11]
    actual("API view equals DB after set stock, order and transfer (product now 11 + 5)")
