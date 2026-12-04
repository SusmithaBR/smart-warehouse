"""FR4: Supplier management and purchase orders."""
import pytest

from conftest import sql, scalar, stock


def new_po(client, sup, wh, prod, qty):
    r = client.post("/api/purchase-orders", json={"supplier_id": sup, "warehouse_id": wh,
                                                  "product_id": prod, "quantity": qty})
    assert r.status_code == 201, r.get_json()
    return r.get_json()


@pytest.mark.tc("TC4.1", "Add / edit / delete suppliers", "Each change saved in DB")
def test_supplier_crud(client, make, actual):
    s = make.supplier()
    sid = s["supplier_id"]
    assert client.put(f"/api/suppliers/{sid}", json={"name": "New Name", "contact": "999"}).status_code == 200
    row = sql("SELECT name, contact FROM suppliers WHERE supplier_id = ?", (sid,))[0]
    assert (row["name"], row["contact"]) == ("New Name", "999")
    assert client.get(f"/api/suppliers/{sid}").get_json()["name"] == "New Name"
    assert client.delete(f"/api/suppliers/{sid}").status_code == 200
    assert scalar("SELECT COUNT(*) FROM suppliers WHERE supplier_id = ?", (sid,)) == 0
    bad = client.post("/api/suppliers", json={"name": ""})
    assert bad.status_code == 400
    actual("create, edit, delete reflected in DB; empty name -> 400")


@pytest.mark.tc("TC4.2", "Create and edit a purchase order", "New PO is PENDING; pending PO edit saved")
def test_po_create_edit(client, make, actual):
    s, w, p = make.supplier(), make.warehouse(), make.product()
    po = new_po(client, s["supplier_id"], w["warehouse_id"], p["product_id"], 25)
    row = sql("SELECT * FROM purchase_orders WHERE order_id = ?", (po["order_id"],))[0]
    assert row["status"] == "PENDING" and row["quantity"] == 25
    r = client.put(f"/api/purchase-orders/{po['order_id']}",
                   json={"supplier_id": s["supplier_id"], "warehouse_id": w["warehouse_id"],
                         "product_id": p["product_id"], "quantity": 40})
    assert r.status_code == 200
    assert scalar("SELECT quantity FROM purchase_orders WHERE order_id = ?", (po["order_id"],)) == 40
    actual("PO saved as PENDING qty 25; edited to 40")


@pytest.mark.tc("TC4.3", "Receive a PO (mark COMPLETED)",
                "Stock rises by PO quantity; inventory row created if missing")
def test_po_receive(client, make, actual):
    s, w, p = make.supplier(), make.warehouse(), make.product()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    po = new_po(client, s["supplier_id"], w["warehouse_id"], p["product_id"], 15)
    r = client.put(f"/api/purchase-orders/{po['order_id']}/status", json={"status": "COMPLETED"})
    assert r.status_code == 200
    assert stock(p["product_id"], w["warehouse_id"]) == 25
    assert scalar("SELECT status FROM purchase_orders WHERE order_id = ?", (po["order_id"],)) == "COMPLETED"

    w2 = make.warehouse()
    assert stock(p["product_id"], w2["warehouse_id"]) is None
    po2 = new_po(client, s["supplier_id"], w2["warehouse_id"], p["product_id"], 9)
    client.put(f"/api/purchase-orders/{po2['order_id']}/status", json={"status": "COMPLETED"})
    assert stock(p["product_id"], w2["warehouse_id"]) == 9
    actual("10 + 15 = 25 after receiving; new warehouse row created with 9")


@pytest.mark.tc("TC4.4", "Cancel PO; changes to non-pending POs",
                "Cancel: no stock change. Completing/editing a non-pending PO: 409")
def test_po_cancel_and_locked(client, make, actual):
    s, w, p = make.supplier(), make.warehouse(), make.product()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    po = new_po(client, s["supplier_id"], w["warehouse_id"], p["product_id"], 20)
    assert client.put(f"/api/purchase-orders/{po['order_id']}/status", json={"status": "CANCELLED"}).status_code == 200
    assert stock(p["product_id"], w["warehouse_id"]) == 10
    again = client.put(f"/api/purchase-orders/{po['order_id']}/status", json={"status": "COMPLETED"})
    assert again.status_code == 409 and stock(p["product_id"], w["warehouse_id"]) == 10

    done = new_po(client, s["supplier_id"], w["warehouse_id"], p["product_id"], 5)
    client.put(f"/api/purchase-orders/{done['order_id']}/status", json={"status": "COMPLETED"})
    assert stock(p["product_id"], w["warehouse_id"]) == 15
    edit = client.put(f"/api/purchase-orders/{done['order_id']}",
                      json={"supplier_id": s["supplier_id"], "warehouse_id": w["warehouse_id"],
                            "product_id": p["product_id"], "quantity": 500})
    twice = client.put(f"/api/purchase-orders/{done['order_id']}/status", json={"status": "COMPLETED"})
    assert edit.status_code == 409 and twice.status_code == 409
    assert scalar("SELECT quantity FROM purchase_orders WHERE order_id = ?", (done["order_id"],)) == 5
    assert stock(p["product_id"], w["warehouse_id"]) == 15
    delete_done = client.delete(f"/api/purchase-orders/{done['order_id']}")
    assert delete_done.status_code == 409
    actual("cancel left stock at 10; complete-after-cancel 409; edit/re-complete of COMPLETED 409 "
           "(stock stays 15, no double receive); deleting COMPLETED 409")
