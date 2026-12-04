# Test suite

These tests check every functional requirement of the project through the REST API, then read the
database directly to make sure the data really changed (not just that the API said 200).

## How it works

- Each run creates a throwaway SQLite file in the temp folder and loads the normal sample data
  (same as `python seed.py --reset`). Your real `backend/warehouse.db` and `ai_settings.json` are never touched.
- API tests use Flask's test client. Most tests create their own products, warehouses and customers,
  so they don't depend on each other or on the random sample data.
- TC7.2 and the frontend tests start the real server (`python app.py`) on a free port with its own temp database.
- Frontend tests use Playwright (headless Chromium) and save screenshots to `tests/screenshots/`.
- After every run, `tests/results.md` holds the full table (Test ID, Requirement, Expected, Actual, Result)
  and `tests/results.json` holds the same data.

## Setup (once)

```
python -m venv .venv
.venv\Scripts\python -m pip install -r tests\requirements.txt
.venv\Scripts\python -m playwright install chromium
```

## Run

From the project folder:

```
.venv\Scripts\python -X utf8 -m pytest -q
```

Only the API tests (no browser): `.venv\Scripts\python -m pytest -q --ignore=tests/test_frontend.py`

Against PostgreSQL / Supabase (TC7.3), use an empty test database, because the suite wipes it:

```
set TEST_DATABASE_URL=postgresql://user:pass@host:5432/testdb
.venv\Scripts\python -X utf8 -m pytest -q
```

## Files

| File | Covers |
|---|---|
| `test_fr1_products.py` | FR1 product management (TC1.1 to TC1.4) |
| `test_fr2_warehouses.py` | FR2 warehouses, stock per warehouse, transfers (TC2.1 to TC2.4) |
| `test_fr3_inventory.py` | FR3 quantity updates, low-stock alerts, real-time view (TC3.1 to TC3.3) |
| `test_fr4_suppliers.py` | FR4 suppliers and purchase orders (TC4.1 to TC4.4) |
| `test_fr5_orders.py` | FR5 orders: placing, best warehouse, split, rollback, status, cancel, concurrency (TC5.1 to TC5.8) |
| `test_fr6_reports.py` | FR6 reports recomputed from the tables (TC6.1 to TC6.4) |
| `test_fr7_database.py` | FR7 schema, restart persistence, PostgreSQL (TC7.1 to TC7.3) |
| `test_crud_oop.py` | CRUD on all 8 entities, layered architecture (TC8.1, TC8.2) |
| `test_payments.py` | Payments (TC9.1) |
| `test_double_submit.py` | Same action sent several times at once (TC4.5, TC5.9, TC9.2) |
| `test_ai_extras.py` | AI features added beyond the document (TC10.1 to TC10.4) |
| `test_frontend.py` | Every page plus a full UI flow (TC11.0 to TC11.12) |
