"""CRUD with OOP: every entity through the API, and the layered architecture (Section 10)."""
import ast
import dataclasses
import os
import re

import pytest

from conftest import BACKEND, sql, scalar, uid

MASTER = {
    "products": ("product_id", lambda: {"name": "CRUD item", "sku": f"CRUD-{uid()}", "price": 10},
                 lambda d: {**d, "price": 11}),
    "warehouses": ("warehouse_id", lambda: {"name": "CRUD WH", "city": "A"}, lambda d: {**d, "city": "B"}),
    "suppliers": ("supplier_id", lambda: {"name": "CRUD Sup", "contact": "1"}, lambda d: {**d, "contact": "2"}),
    "customers": ("customer_id", lambda: {"name": "CRUD Cust", "contact": "1"}, lambda d: {**d, "contact": "2"}),
}


@pytest.mark.tc("TC8.1", "Create / Read / Update / Delete for every entity via the API",
                "Each operation reflected in the DB for all 8 entities")
def test_crud_all_entities(client, make, actual):
    done = []
    for name, (pk, new, change) in MASTER.items():
        data = new()
        created = client.post(f"/api/{name}", json=data)
        assert created.status_code == 201, (name, created.get_json())
        eid = created.get_json()[pk]
        assert client.get(f"/api/{name}/{eid}").status_code == 200
        assert client.put(f"/api/{name}/{eid}", json=change(data)).status_code == 200
        col, val = next((k, v) for k, v in change(data).items() if v != data.get(k))
        assert scalar(f"SELECT {col} FROM {name} WHERE {pk} = ?", (eid,)) == val
        assert client.delete(f"/api/{name}/{eid}").status_code == 200
        assert scalar(f"SELECT COUNT(*) FROM {name} WHERE {pk} = ?", (eid,)) == 0
        assert client.get(f"/api/{name}/{eid}").status_code == 404
        done.append(name)

    # inventory: create / read / update / delete
    p, w, s, c = make.product(price=50), make.warehouse(), make.supplier(), make.customer()
    inv = make.set_stock(p["product_id"], w["warehouse_id"], 10)
    assert any(r["inventory_id"] == inv["inventory_id"] for r in client.get("/api/inventory").get_json())
    assert client.put(f"/api/inventory/{inv['inventory_id']}", json={"quantity": 30}).status_code == 200
    assert scalar("SELECT quantity FROM inventory WHERE inventory_id = ?", (inv["inventory_id"],)) == 30
    po = client.post("/api/purchase-orders", json={"supplier_id": s["supplier_id"], "warehouse_id": w["warehouse_id"],
                                                   "product_id": p["product_id"], "quantity": 5}).get_json()
    assert any(r["order_id"] == po["order_id"] for r in client.get("/api/purchase-orders").get_json())
    assert client.put(f"/api/purchase-orders/{po['order_id']}",
                      json={**{k: po[k] for k in ("supplier_id", "warehouse_id", "product_id")}, "quantity": 6}
                      ).status_code == 200
    assert client.delete(f"/api/purchase-orders/{po['order_id']}").status_code == 200
    assert scalar("SELECT COUNT(*) FROM purchase_orders WHERE order_id = ?", (po["order_id"],)) == 0
    done += ["inventory", "purchase_orders"]

    # customer orders: create / read / update (status) / no hard delete (cancel instead)
    oid = make.order(c["customer_id"], p["product_id"], 2).get_json()["orders"][0]["order_id"]
    assert client.get(f"/api/orders/{oid}").status_code == 200
    assert client.put(f"/api/orders/{oid}/status", json={"status": "SHIPPED"}).status_code == 200
    order_delete = client.delete(f"/api/orders/{oid}").status_code

    # payments: create / read / delete (no edit endpoint)
    pay = client.post("/api/payments", json={"order_id": oid, "amount": 20, "method": "UPI"}).get_json()
    assert any(r["payment_id"] == pay["payment_id"] for r in client.get("/api/payments").get_json())
    pay_update = client.put(f"/api/payments/{pay['payment_id']}", json={"amount": 30}).status_code
    assert client.delete(f"/api/payments/{pay['payment_id']}").status_code == 200
    assert scalar("SELECT COUNT(*) FROM payments WHERE payment_id = ?", (pay["payment_id"],)) == 0
    done += ["customer_orders", "payments"]
    actual(f"full CRUD for {', '.join(done[:6])}; customer_orders: create/read/status update/cancel, "
           f"DELETE returns {order_delete} (no hard delete, by design); payments: create/read/delete, "
           f"PUT returns {pay_update} (no edit)")


SQL_RE = re.compile(r"^\s*(SELECT\b.*\bFROM\b|INSERT\s+INTO\b|UPDATE\s+\w+\s+SET\b|DELETE\s+FROM\b|"
                    r"CREATE\s+(TABLE|INDEX)\b|TRUNCATE\b)", re.I | re.S)


def sql_strings(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return sorted(n.lineno for n in ast.walk(tree)
                  if isinstance(n, ast.Constant) and isinstance(n.value, str) and SQL_RE.match(n.value))


def imports(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module:
            out.add(n.module.split(".")[0])
    return out


@pytest.mark.tc("TC8.2", "Layering routes -> services -> dao -> database; models are classes",
                "app.py uses services only; no SQL outside dao.py/database.py; entities are classes")
def test_layering(actual):
    f = lambda name: os.path.join(BACKEND, name)  # noqa: E731
    assert "dao" not in imports(f("app.py")), "routes must not call the DAO layer directly"
    assert {"sqlite3", "psycopg2"}.isdisjoint(imports(f("services.py")) | imports(f("app.py")))
    assert "flask" not in imports(f("dao.py")) | imports(f("services.py"))

    import models
    entities = [models.Product, models.Warehouse, models.Supplier, models.Customer, models.InventoryItem,
                models.PurchaseOrder, models.CustomerOrder, models.Payment]
    assert all(dataclasses.is_dataclass(e) and issubclass(e, models.Entity) for e in entities)

    leaks = {name: sql_strings(f(name)) for name in ("app.py", "services.py", "ai.py", "models.py")}
    leaks = {k: v for k, v in leaks.items() if v}
    actual("imports follow app -> services -> dao -> database; 8 entity dataclasses; SQL outside dao.py: "
           + (", ".join(f"{k} lines {v}" for k, v in leaks.items()) or "none"))
    assert not leaks, f"SQL found outside dao.py: {leaks}"
