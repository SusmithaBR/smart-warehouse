"""FR7: Database integration (Section 9 tables, persistence, PostgreSQL)."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

import pytest

from conftest import BACKEND, db, sql, uid

# Section 9 design (+ customer_orders.customer_id added for the ER "places" link)
TABLES = {
    "products": ["product_id", "name", "sku", "price"],
    "warehouses": ["warehouse_id", "name", "city"],
    "inventory": ["inventory_id", "product_id", "warehouse_id", "quantity"],
    "suppliers": ["supplier_id", "name", "contact"],
    "purchase_orders": ["order_id", "supplier_id", "warehouse_id", "product_id", "quantity", "order_date", "status"],
    "customers": ["customer_id", "name", "contact"],
    "customer_orders": ["order_id", "customer_id", "product_id", "warehouse_id", "quantity", "order_date", "status"],
    "payments": ["payment_id", "order_id", "amount", "payment_date", "method"],
}
FKS = {
    ("inventory", "product_id"): "products", ("inventory", "warehouse_id"): "warehouses",
    ("purchase_orders", "supplier_id"): "suppliers", ("purchase_orders", "warehouse_id"): "warehouses",
    ("purchase_orders", "product_id"): "products", ("customer_orders", "customer_id"): "customers",
    ("customer_orders", "product_id"): "products", ("customer_orders", "warehouse_id"): "warehouses",
    ("payments", "order_id"): "customer_orders",
}


def describe(table):
    """Return (columns, primary key columns, {fk column: referenced table}) for either engine."""
    if db.is_pg:
        cols = [r["column_name"] for r in sql(
            "SELECT column_name FROM information_schema.columns WHERE table_name = ? ORDER BY ordinal_position", (table,))]
        pk = [r["column_name"] for r in sql("""
            SELECT k.column_name FROM information_schema.table_constraints t
            JOIN information_schema.key_column_usage k ON k.constraint_name = t.constraint_name
            WHERE t.table_name = ? AND t.constraint_type = 'PRIMARY KEY'""", (table,))]
        fks = {r["column_name"]: r["ref"] for r in sql("""
            SELECT k.column_name, c.table_name AS ref FROM information_schema.table_constraints t
            JOIN information_schema.key_column_usage k ON k.constraint_name = t.constraint_name
            JOIN information_schema.constraint_column_usage c ON c.constraint_name = t.constraint_name
            WHERE t.table_name = ? AND t.constraint_type = 'FOREIGN KEY'""", (table,))}
        return cols, pk, fks
    info = sql(f"PRAGMA table_info({table})")
    fks = {r["from"]: r["table"] for r in sql(f"PRAGMA foreign_key_list({table})")}
    return [r["name"] for r in info], [r["name"] for r in info if r["pk"]], fks


@pytest.mark.tc("TC7.1", "All 8 tables with columns, PKs, FKs, UNIQUE(product, warehouse)",
                "Schema matches Section 9 design")
def test_schema(actual):
    for table, expected in TABLES.items():
        cols, pk, fks = describe(table)
        assert cols, f"table {table} missing"
        assert set(expected) <= set(cols), f"{table} missing columns {set(expected) - set(cols)}"
        assert pk == [expected[0]], f"{table} primary key is {pk}"
        for (t, col), ref in FKS.items():
            if t == table:
                assert fks.get(col) == ref, f"{table}.{col} should reference {ref}"

    # UNIQUE(product_id, warehouse_id) and other constraints are enforced by the database itself
    row = sql("SELECT product_id, warehouse_id FROM inventory LIMIT 1")[0]
    p, w = row["product_id"], row["warehouse_id"]
    from database import IntegrityViolation
    for bad in [
        ("INSERT INTO inventory (product_id, warehouse_id, quantity) VALUES (?, ?, 1)", (p, w)),  # duplicate pair
        ("INSERT INTO inventory (product_id, warehouse_id, quantity) VALUES (?, ?, 1)", (999999, w)),  # bad FK
        ("UPDATE inventory SET quantity = -1 WHERE product_id = ?", (p,)),  # CHECK quantity >= 0
    ]:
        with pytest.raises(IntegrityViolation):
            with db.transaction() as cur:
                cur.execute(*bad)
    actual(f"8 tables, columns/PKs/FKs as designed ({db.engine}); DB rejects duplicate (product, warehouse), "
           "unknown product FK and negative stock")


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_server(env, port):
    proc = subprocess.Popen([sys.executable, "app.py"], cwd=BACKEND, env={**env, "PORT": str(port)},
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1)
            return proc
        except Exception:
            time.sleep(0.5)
    proc.kill()
    raise RuntimeError("server did not start")


@pytest.mark.tc("TC7.2", "Data persists after restarting the server",
                "Product created before restart is still there after restart")
def test_persistence_after_restart(actual):
    env = dict(os.environ)
    env["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(prefix="sw-restart-"), "restart.db")
    env["SEED_ON_EMPTY"] = "true"
    port = _free_port()
    base = f"http://127.0.0.1:{port}/api"
    sku = f"PERSIST-{uid()}"

    proc = _start_server(env, port)
    try:
        req = urllib.request.Request(f"{base}/products", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"name": "Persist me", "sku": sku, "price": 1}).encode())
        urllib.request.urlopen(req)
        before = len(json.load(urllib.request.urlopen(f"{base}/products")))
    finally:
        proc.terminate()
        proc.wait(10)

    proc = _start_server(env, port)
    try:
        after = json.load(urllib.request.urlopen(f"{base}/products"))
    finally:
        proc.terminate()
        proc.wait(10)
    assert sku in [p["sku"] for p in after]
    assert len(after) == before
    actual(f"real server stopped and started again: product {sku} still there, {len(after)} products both times "
           "(no re-seed)")


@pytest.mark.tc("TC7.3", "Same suite on PostgreSQL", "All tests pass with DATABASE_URL pointing to PostgreSQL")
def test_postgres(actual):
    if not db.is_pg:
        pytest.skip("No PostgreSQL available here (no Docker, no local server). "
                    "Run with TEST_DATABASE_URL=postgresql://... to cover it.")
    assert db.engine == "PostgreSQL"
    actual("whole suite ran against PostgreSQL")
