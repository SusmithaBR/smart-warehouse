-- ============================================================
-- Smart Warehouse & Supply Chain Management System
-- DATA TIER: PostgreSQL / Supabase schema (Section 9 Database Design)
-- Run this in Supabase > SQL Editor, or let the backend create it
-- automatically on first start (it runs the same statements).
-- ============================================================
CREATE TABLE IF NOT EXISTS products (
    product_id   SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    sku          TEXT NOT NULL UNIQUE,
    price        NUMERIC(12,2) NOT NULL CHECK (price >= 0)
);
CREATE TABLE IF NOT EXISTS warehouses (
    warehouse_id SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    city         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory (
    inventory_id SERIAL PRIMARY KEY,
    product_id   INTEGER NOT NULL REFERENCES products(product_id) ON DELETE CASCADE,
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id) ON DELETE CASCADE,
    quantity     INTEGER NOT NULL DEFAULT 0 CHECK (quantity >= 0),
    UNIQUE (product_id, warehouse_id)
);
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id  SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    contact      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS purchase_orders (
    order_id     SERIAL PRIMARY KEY,
    supplier_id  INTEGER NOT NULL REFERENCES suppliers(supplier_id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    order_date   TIMESTAMP NOT NULL,
    status       TEXT NOT NULL DEFAULT 'PENDING'
);
CREATE TABLE IF NOT EXISTS customers (
    customer_id  SERIAL PRIMARY KEY,
    name         TEXT NOT NULL,
    contact      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customer_orders (
    order_id     SERIAL PRIMARY KEY,
    customer_id  INTEGER REFERENCES customers(customer_id),
    product_id   INTEGER NOT NULL REFERENCES products(product_id),
    warehouse_id INTEGER NOT NULL REFERENCES warehouses(warehouse_id),
    quantity     INTEGER NOT NULL CHECK (quantity > 0),
    order_date   TIMESTAMP NOT NULL,
    status       TEXT NOT NULL DEFAULT 'PLACED'
);
CREATE TABLE IF NOT EXISTS payments (
    payment_id   SERIAL PRIMARY KEY,
    order_id     INTEGER NOT NULL REFERENCES customer_orders(order_id) ON DELETE CASCADE,
    amount       NUMERIC(12,2) NOT NULL CHECK (amount > 0),
    payment_date TIMESTAMP NOT NULL,
    method       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_inventory_product ON inventory(product_id);
CREATE INDEX IF NOT EXISTS idx_orders_product ON customer_orders(product_id);
CREATE INDEX IF NOT EXISTS idx_po_supplier ON purchase_orders(supplier_id);
