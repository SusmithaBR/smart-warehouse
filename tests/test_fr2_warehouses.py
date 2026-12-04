"""FR2: Warehouse management (multiple warehouses, stock per warehouse, transfers)."""
import pytest

from conftest import sql, scalar, stock


@pytest.mark.tc("TC2.1", "Add / edit / delete warehouses; list shows units, product lines, stock value",
                "CRUD saved in DB; list figures equal DB totals")
def test_warehouse_crud_and_totals(client, make, actual):
    wh = make.warehouse(name="TC21 Depot")
    wid = wh["warehouse_id"]
    r = client.put(f"/api/warehouses/{wid}", json={"name": "TC21 Depot Renamed", "city": "Guntur"})
    assert r.status_code == 200
    row = sql("SELECT name, city FROM warehouses WHERE warehouse_id = ?", (wid,))[0]
    assert (row["name"], row["city"]) == ("TC21 Depot Renamed", "Guntur")

    p1, p2 = make.product(price=10), make.product(price=2.5)
    make.set_stock(p1["product_id"], wid, 7)
    make.set_stock(p2["product_id"], wid, 4)
    listed = next(w for w in client.get("/api/warehouses").get_json() if w["warehouse_id"] == wid)
    assert listed["total_units"] == 11 and listed["product_lines"] == 2
    assert float(listed["stock_value"]) == pytest.approx(7 * 10 + 4 * 2.5)

    # every warehouse in the list matches an independent DB calculation
    for w in client.get("/api/warehouses").get_json():
        units = scalar("SELECT COALESCE(SUM(quantity),0) FROM inventory WHERE warehouse_id = ?", (w["warehouse_id"],))
        assert w["total_units"] == units

    empty = make.warehouse()
    assert client.delete(f"/api/warehouses/{empty['warehouse_id']}").status_code == 200
    assert scalar("SELECT COUNT(*) FROM warehouses WHERE warehouse_id = ?", (empty["warehouse_id"],)) == 0
    actual("create/edit/delete saved; list shows 11 units, 2 lines, value 80.0; all warehouses match DB")


@pytest.mark.tc("TC2.2", "Track stock per warehouse (GET /api/warehouses/{id})",
                "Stock list equals that warehouse's inventory rows")
def test_stock_per_warehouse(client, actual):
    for wid in [r["warehouse_id"] for r in sql("SELECT warehouse_id FROM warehouses")]:
        api = {(s["product_id"], s["quantity"]) for s in client.get(f"/api/warehouses/{wid}").get_json()["stock"]}
        db = {(r["product_id"], r["quantity"]) for r in
              sql("SELECT product_id, quantity FROM inventory WHERE warehouse_id = ?", (wid,))}
        assert api == db, f"warehouse {wid}"
    actual("every warehouse's stock list equals its inventory rows")


@pytest.mark.tc("TC2.3", "Transfer stock between warehouses",
                "Source decreases and destination increases by the same amount")
def test_transfer(client, make, actual):
    p, a, b = make.product(), make.warehouse(), make.warehouse()
    make.set_stock(p["product_id"], a["warehouse_id"], 30)
    make.set_stock(p["product_id"], b["warehouse_id"], 5)
    total_before = scalar("SELECT SUM(quantity) FROM inventory")
    r = client.post("/api/inventory/transfer", json={"product_id": p["product_id"], "quantity": 12,
                                                     "from_warehouse_id": a["warehouse_id"],
                                                     "to_warehouse_id": b["warehouse_id"]})
    assert r.status_code == 200, r.get_json()
    assert stock(p["product_id"], a["warehouse_id"]) == 18
    assert stock(p["product_id"], b["warehouse_id"]) == 17
    assert scalar("SELECT SUM(quantity) FROM inventory") == total_before

    # destination without an inventory row gets one
    c = make.warehouse()
    r = client.post("/api/inventory/transfer", json={"product_id": p["product_id"], "quantity": 3,
                                                     "from_warehouse_id": a["warehouse_id"],
                                                     "to_warehouse_id": c["warehouse_id"]})
    assert r.status_code == 200 and stock(p["product_id"], c["warehouse_id"]) == 3
    actual("30/5 -> 18/17 after moving 12; system total unchanged; new destination row created (3)")


@pytest.mark.tc("TC2.4", "Invalid transfers", "Too much: 409 and no change. Same source/destination: 400")
def test_transfer_invalid(client, make, actual):
    p, a, b = make.product(), make.warehouse(), make.warehouse()
    make.set_stock(p["product_id"], a["warehouse_id"], 8)
    make.set_stock(p["product_id"], b["warehouse_id"], 2)
    r = client.post("/api/inventory/transfer", json={"product_id": p["product_id"], "quantity": 9,
                                                     "from_warehouse_id": a["warehouse_id"],
                                                     "to_warehouse_id": b["warehouse_id"]})
    assert r.status_code == 409
    assert (stock(p["product_id"], a["warehouse_id"]), stock(p["product_id"], b["warehouse_id"])) == (8, 2)
    same = client.post("/api/inventory/transfer", json={"product_id": p["product_id"], "quantity": 1,
                                                        "from_warehouse_id": a["warehouse_id"],
                                                        "to_warehouse_id": a["warehouse_id"]})
    assert same.status_code == 400
    assert stock(p["product_id"], a["warehouse_id"]) == 8
    actual(f"9 of 8 -> 409 '{r.get_json()['error']}', stock still 8/2; same warehouse -> 400")
