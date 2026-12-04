"""
DATA TIER — database connection management.

Supports two engines with the same code:
  * PostgreSQL / Supabase  -> set DATABASE_URL=postgresql://user:pass@host:5432/postgres
  * SQLite (local default) -> used automatically when DATABASE_URL is not set

All SQL in the DAO layer is written with '?' placeholders; this module
translates them to '%s' for PostgreSQL.
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_env_file():
    """Read KEY=VALUE lines from backend/.env (no extra library needed)."""
    path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                key, val = line.split("=", 1)
                os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_env_file()

# Use Indian time for order dates and AI "today", even on servers that run in UTC
os.environ.setdefault("TZ", "Asia/Kolkata")
if hasattr(__import__("time"), "tzset"):
    __import__("time").tzset()

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
SQLITE_PATH = os.getenv("SQLITE_PATH", os.path.join(BASE_DIR, "warehouse.db"))


class IntegrityViolation(Exception):
    """Raised when the database rejects a write (FK / UNIQUE / CHECK)."""


def _clean(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    return value


class Cursor:
    """Thin wrapper giving one API (dict rows, '?' params) for both engines."""

    def __init__(self, raw_cursor, is_pg):
        self._cur = raw_cursor
        self._pg = is_pg

    def execute(self, sql, params=()):
        if self._pg:
            sql = sql.replace("?", "%s")
        try:
            self._cur.execute(sql, tuple(params))
        except Exception as exc:  # map driver-specific integrity errors
            name = type(exc).__name__
            if isinstance(exc, sqlite3.IntegrityError) or "IntegrityError" in name or "Violation" in name:
                raise IntegrityViolation(str(exc).split("\n")[0]) from exc
            raise
        return self

    @property
    def rowcount(self):
        return self._cur.rowcount

    def fetchone(self):
        row = self._cur.fetchone()
        return None if row is None else {k: _clean(v) for k, v in dict(row).items()}

    def fetchall(self):
        return [{k: _clean(v) for k, v in dict(r).items()} for r in self._cur.fetchall()]


class Database:
    def __init__(self):
        self.is_pg = DATABASE_URL.startswith("postgres")

    @property
    def engine(self):
        return "PostgreSQL" if self.is_pg else "SQLite"

    def _connect(self):
        if self.is_pg:
            import psycopg2
            import psycopg2.extras
            conn = psycopg2.connect(DATABASE_URL)
            return conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        conn = sqlite3.connect(SQLITE_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn, conn.cursor()

    @contextmanager
    def transaction(self):
        """One unit of work: commit on success, roll back on any error."""
        conn, raw = self._connect()
        try:
            yield Cursor(raw, self.is_pg)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---------------------------------------------------------------- schema
    def schema_sql(self):
        if self.is_pg:
            pk, ts, num = "SERIAL PRIMARY KEY", "TIMESTAMP", "NUMERIC(12,2)"
        else:
            pk, ts, num = "INTEGER PRIMARY KEY AUTOINCREMENT", "TEXT", "REAL"
        return SCHEMA_TEMPLATE.format(PK=pk, TS=ts, NUM=num)

    def init_schema(self):
        with self.transaction() as cur:
            for stmt in self.schema_sql().split(";"):
                if stmt.strip():
                    cur.execute(stmt)


# Tables exactly as in Section 9 (Database Design) and the ER diagram.
# customer_orders.customer_id implements the ER "Customers places CustomerOrders" link.
SCHEMA_TEMPLATE = """
CREATE TABLE IF NOT EXISTS products (
    product_id   {PK},
    name         TEXT NOT NULL,
    sku          TEXT NOT NULL UNIQUE,
    price        {NUM} NOT NULL CHECK (price >= 0)
);
CREATE TABLE IF NOT EXISTS warehouses (
    warehouse_id {PK},
    name         TEXT NOT NULL,
    city         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    inventory_id {PK},
    product_id   INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id) ON DELETE CASCADE,
    quantity     INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    UNIQUE (product_id, warehouse_id)
);
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id  {PK},
    name         TEXT NOT NULL,
    contact      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    order_id     {PK},
    supplier_id  INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    order_date   {TS} NOT NULL,
    status       TEXT NOT NULL DEFAULT 'PENDING'
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id  {PK},
    name         TEXT NOT NULL,
    contact      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customer_orders (
    order_id     {PK},
    customer_id  INTEGER REFERENCES customers(customer_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    order_date   {TS} NOT NULL,
    status       TEXT NOT NULL DEFAULT 'PLACED'
);
CREATE TABLE IF NOT EXISTS payments (
    payment_id   {PK},
    order_id     INTEGER NOT NULL REFERENCES customer_orders(order_id) ON DELETE CASCADE,
    amount       {NUM} NOT NULL CHECK (amount > 0),
    payment_date {TS} NOT NULL,
    method       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inventory_product ON inventory(product_id);
CREATE INDEX IF NOT EXISTS idx_orders_product ON customer_orders(product_id);
CREATE INDEX IF NOT EXISTS idx_po_supplier ON purchase_orders(supplier_id)
"""

db = Database()
