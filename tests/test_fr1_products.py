"""FR1: Product management (add, edit, delete, view all)."""
import pytest

from conftest import sql, scalar, uid


@pytest.mark.tc("TC1.1", "Add a product (name, SKU, price)", "201, product stored in DB and shown in list")
def test_add_product(client, actual):
    sku = f"tc11-{uid()}"
    r = client.post("/api/products", json={"name": "Steel Bolt", "sku": sku, "price": 12.5})
    assert r.status_code == 201, r.get_json()
    pid = r.get_json()["product_id"]

    row = sql("SELECT * FROM products WHERE product_id = ?", (pid,))[0]
    assert (row["name"], row["sku"], float(row["price"])) == ("Steel Bolt", sku.upper(), 12.5)
    assert pid in [p["product_id"] for p in client.get("/api/products").get_json()]
    actual(f"201, row {pid} saved (SKU stored upper-case as {row['sku']}), listed")


@pytest.mark.tc("TC1.2", "Edit product name/price", "200, new name and price saved in DB")
def test_edit_product(client, make, actual):
    p = make.product(price=50)
    r = client.put(f"/api/products/{p['product_id']}", json={"name": "Renamed", "sku": p["sku"], "price": 75.25})
    assert r.status_code == 200, r.get_json()
    row = sql("SELECT name, price FROM products WHERE product_id = ?", (p["product_id"],))[0]
    assert row["name"] == "Renamed" and float(row["price"]) == 75.25
    actual("200, DB shows Renamed / 75.25")


@pytest.mark.tc("TC1.3", "Delete product (unused vs used by orders)",
                "Unused: removed. Used by an order: 409 with clear message, row kept")
def test_delete_product(client, make, actual):
    unused = make.product()
    r = client.delete(f"/api/products/{unused['product_id']}")
    assert r.status_code == 200
    assert scalar("SELECT COUNT(*) FROM products WHERE product_id = ?", (unused["product_id"],)) == 0
    assert client.get(f"/api/products/{unused['product_id']}").status_code == 404

    used, wh, cust = make.product(), make.warehouse(), make.customer()
    make.set_stock(used["product_id"], wh["warehouse_id"], 10)
    assert make.order(cust["customer_id"], used["product_id"], 2).status_code == 201
    r = client.delete(f"/api/products/{used['product_id']}")
    msg = r.get_json().get("error", "")
    assert r.status_code == 409, r.get_json()
    assert "used by existing orders" in msg
    assert scalar("SELECT COUNT(*) FROM products WHERE product_id = ?", (used["product_id"],)) == 1
    actual(f"Unused deleted (then 404); used -> 409 '{msg}', row kept")


@pytest.mark.tc("TC1.4", "View all products + validation",
                "List matches DB; duplicate SKU 409; negative price 400; missing name 400; nothing inserted")
def test_list_and_validation(client, make, actual):
    listed = client.get("/api/products").get_json()
    assert len(listed) == scalar("SELECT COUNT(*) FROM products")
    db_stock = {r["product_id"]: r["s"] for r in
                sql("SELECT product_id, COALESCE(SUM(quantity),0) AS s FROM inventory GROUP BY product_id")}
    assert all(p["total_stock"] == db_stock.get(p["product_id"], 0) for p in listed)

    existing = make.product()
    before = scalar("SELECT COUNT(*) FROM products")
    dup = client.post("/api/products", json={"name": "Dup", "sku": existing["sku"].lower(), "price": 1})
    neg = client.post("/api/products", json={"name": "Neg", "sku": f"N-{uid()}", "price": -5})
    noname = client.post("/api/products", json={"sku": f"X-{uid()}", "price": 5})
    assert dup.status_code == 409, dup.get_json()
    assert neg.status_code == 400 and noname.status_code == 400
    assert scalar("SELECT COUNT(*) FROM products") == before
    actual(f"list={len(listed)} rows = DB; dup={dup.status_code} '{dup.get_json()['error']}', "
           f"neg={neg.status_code}, no name={noname.status_code}; count unchanged")
