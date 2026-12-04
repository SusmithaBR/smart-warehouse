"""
Shared setup for the API test suite.

Every test session gets its own throwaway SQLite file (or the PostgreSQL database in
TEST_DATABASE_URL), loaded with the normal sample data, so the real backend/warehouse.db
is never touched. Tests talk to the backend only through the REST API (Flask test
client) and then read the database directly to check what was really stored.
"""
import json
import os
import sys
import tempfile
import uuid

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")
TMP_DIR = tempfile.mkdtemp(prefix="sw-tests-")

# These must be set before the backend is imported, because database.py reads them at import time.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "")
os.environ["SQLITE_PATH"] = os.path.join(TMP_DIR, "test_warehouse.db")
os.environ["AI_SETTINGS_PATH"] = os.path.join(TMP_DIR, "ai_settings.json")
os.environ["SEED_ON_EMPTY"] = "false"
sys.path.insert(0, BACKEND)

from database import db  # noqa: E402
import seed  # noqa: E402

db.init_schema()
with db.transaction() as _cur:      # same as `python seed.py --reset`
    seed.clear(_cur)
    seed.seed(_cur)

from app import app  # noqa: E402

RESULTS = []


# ----------------------------------------------------------------- fixtures
@pytest.fixture(scope="session")
def client():
    app.config["TESTING"] = True
    return app.test_client()


@pytest.fixture
def actual(request):
    """Tests call actual("what really happened") so the report can show it."""
    notes = []
    request.node._actual = notes
    return notes.append


def sql(query, params=()):
    """Read the database directly (independent of the API)."""
    with db.transaction() as cur:
        return cur.execute(query, params).fetchall()


def scalar(query, params=()):
    rows = sql(query, params)
    return list(rows[0].values())[0] if rows else None


def stock(product_id, warehouse_id):
    return scalar("SELECT quantity FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                  (product_id, warehouse_id))


def uid():
    return uuid.uuid4().hex[:8].upper()


class Factory:
    """Creates fresh test data through the API so each test is independent of the seed."""

    def __init__(self, client):
        self.c = client

    def product(self, price=100.0, name=None):
        r = self.c.post("/api/products", json={"name": name or f"Test Product {uid()}",
                                               "sku": f"TST-{uid()}", "price": price})
        assert r.status_code == 201, r.get_json()
        return r.get_json()

    def warehouse(self, name=None):
        r = self.c.post("/api/warehouses", json={"name": name or f"Test WH {uid()}", "city": "Testville"})
        assert r.status_code == 201, r.get_json()
        return r.get_json()

    def supplier(self):
        r = self.c.post("/api/suppliers", json={"name": f"Test Supplier {uid()}", "contact": "000"})
        assert r.status_code == 201, r.get_json()
        return r.get_json()

    def customer(self):
        r = self.c.post("/api/customers", json={"name": f"Test Customer {uid()}", "contact": "000"})
        assert r.status_code == 201, r.get_json()
        return r.get_json()

    def set_stock(self, product_id, warehouse_id, qty):
        r = self.c.post("/api/inventory", json={"product_id": product_id, "warehouse_id": warehouse_id,
                                                "quantity": qty})
        assert r.status_code == 201, r.get_json()
        return r.get_json()

    def order(self, customer_id, product_id, qty, warehouse_id=None):
        payload = {"customer_id": customer_id, "product_id": product_id, "quantity": qty}
        if warehouse_id:
            payload["warehouse_id"] = warehouse_id
        return self.c.post("/api/orders", json=payload)


@pytest.fixture
def make(client):
    return Factory(client)


# ----------------------------------------------------------------- report
def pytest_configure(config):
    config.addinivalue_line("markers", "tc(test_id, requirement, expected): test case metadata for the report")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    marker = item.get_closest_marker("tc")
    if marker is None:
        return
    if rep.when == "call" or (rep.when == "setup" and rep.outcome != "passed"):
        test_id, requirement, expected = marker.args
        notes = getattr(item, "_actual", [])
        if rep.passed:
            status, act = "PASS", "; ".join(notes) or "As expected"
        elif rep.skipped:
            status = "SKIP"
            act = str(rep.longrepr[2]) if isinstance(rep.longrepr, tuple) else str(rep.longrepr)
        else:
            status = "FAIL"
            msg = getattr(call.excinfo, "value", "")
            act = "; ".join(notes) or (str(msg).splitlines()[0] if str(msg) else "assertion failed")
        RESULTS.append({"id": test_id, "requirement": requirement, "expected": expected,
                        "actual": act, "status": status, "test": item.nodeid})


def pytest_sessionfinish(session, exitstatus):
    if not RESULTS:
        return
    def key(r):
        return tuple(int(x) for x in r["id"][2:].split("."))
    rows = sorted(RESULTS, key=key)
    out = os.path.join(os.path.dirname(__file__), "results.md")
    passed = sum(r["status"] == "PASS" for r in rows)
    failed = sum(r["status"] == "FAIL" for r in rows)
    skipped = sum(r["status"] == "SKIP" for r in rows)
    lines = [f"# Test results ({db.engine})", "",
             f"Passed: {passed}, Failed: {failed}, Skipped: {skipped}", "",
             "| Test ID | Requirement | Expected | Actual | Result |", "|---|---|---|---|---|"]
    for r in rows:
        cells = [r["id"], r["requirement"], r["expected"], r["actual"], r["status"]]
        lines.append("| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in cells) + " |")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(os.path.dirname(__file__), "results.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)
