# Smart Warehouse & Supply Chain Management System — 3-Tier Web Application

Guide / Mentor: **Karunakar Eede**

**Live demo: https://smart-warehouse-sooty.vercel.app**

The live demo runs on Vercel with sample data. Changes you make there are temporary and go back
to the sample data from time to time.

A full web version of the project: the frontend (website), the backend (REST API with
Service + DAO layers, OOP) and the database (Supabase PostgreSQL, or SQLite for quick local runs)
are connected end to end. Every table and feature from the project document is included.

## 3-tier architecture

```
┌──────────────────────────────┐
│ 1. PRESENTATION TIER         │  frontend/   HTML · CSS · JavaScript (no frameworks)
│    Website in the browser    │  Dashboard, forms, tables, charts, reports
└──────────────┬───────────────┘
               │  HTTP / JSON  (fetch → /api/...)
┌──────────────▼───────────────┐
│ 2. APPLICATION TIER          │  backend/    Python · Flask
│    app.py      Controllers   │  REST endpoints, error handling
│    services.py Service layer │  Business logic: stock checks, best-warehouse
│                              │  selection, transfers, PO receiving, reports
│    dao.py      DAO layer     │  All SQL / CRUD, one DAO per table
│    models.py   OOP entities  │  Product, Warehouse, Order, Payment… (class diagram)
│    ai.py       AI engine     │  scikit-learn forecasting, stockout prediction,
│                              │  smart reorder, supplier scores, anomaly detection
└──────────────┬───────────────┘
               │  SQL (psycopg2 / sqlite3), transactions
┌──────────────▼───────────────┐
│ 3. DATA TIER                 │  database/schema.sql
│    Supabase PostgreSQL       │  8 tables with PK / FK / UNIQUE / CHECK
│    (or local SQLite)         │
└──────────────────────────────┘
```

## Run it (2 minutes)

Requirements: Python 3.9+

```bash
cd backend
pip install -r requirements.txt
python app.py
```

Open **http://localhost:5000**. On first start the database is created and loaded with
sample data (6 warehouses, 20 products, 6 suppliers, 12 customers, 120 days of order history
(~700 orders) with trends and weekly patterns, 75 purchase orders, payments) so the AI has data to learn from. On Windows you can double-click `run.bat`.

Reset the sample data at any time: `python seed.py --reset`

> **Upgrading from the first version?** Your old `warehouse.db` only has 45 days of data. Run
> `python -m pip install -r requirements.txt` and then `python seed.py --reset` once, so the AI gets the
> 120-day history.

## Put it online

See **DEPLOY.md**: free hosting on Render + Supabase, giving a public `https://….onrender.com` link.

## Connect to Supabase PostgreSQL

1. Create a Supabase project → **Project Settings → Database → Connection string (URI)**.
2. Copy `backend/.env.example` to `backend/.env` and set the **Session pooler** string:
   ```
   DATABASE_URL=postgresql://postgres.YOUR-REF:YOUR-PASSWORD@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
   ```
3. Run `python app.py`. Tables are created automatically (or run `database/schema.sql`
   in the Supabase SQL Editor first). The sidebar shows **Data: PostgreSQL** when connected.

Without `DATABASE_URL` the app uses a local SQLite file (`backend/warehouse.db`). The same code
works on both.

## Database tables (Section 9)

| Table | Columns |
|---|---|
| products | product_id PK, name, sku UNIQUE, price |
| warehouses | warehouse_id PK, name, city |
| inventory | inventory_id PK, product_id FK, warehouse_id FK, quantity |
| suppliers | supplier_id PK, name, contact |
| purchase_orders | order_id PK, supplier_id FK, warehouse_id FK, product_id FK, quantity, order_date, status (PENDING / COMPLETED / CANCELLED) |
| customers | customer_id PK, name, contact |
| customer_orders | order_id PK, customer_id FK, product_id FK, warehouse_id FK, quantity, order_date, status (PLACED / SHIPPED / DELIVERED / CANCELLED) |
| payments | payment_id PK, order_id FK, amount, payment_date, method (UPI / Card / Net Banking / Cash) |

`customer_orders.customer_id` is the "Customers *places* CustomerOrders" link from the ER diagram.

## Features (functional requirements)

| Requirement | Where in the website |
|---|---|
| Product management (add / edit / delete / view) | Products |
| Warehouse management, stock per warehouse | Warehouses |
| Update inventory, real-time stock, low-stock alerts | Inventory (list + matrix view, adjustable alert level, sidebar badge) |
| Transfer stock between warehouses | Inventory → Transfer Stock |
| Supplier management | Suppliers |
| Create / edit / track purchase orders | Purchase Orders. **Receive** adds the stock to the warehouse automatically |
| Place customer orders with **AI best-warehouse selection** | Customer Orders → Place Order |
| Update inventory after order, track order status | Ship / Deliver / Cancel (cancel returns stock), order tracking timeline |
| Payments for orders | Payments, or ₹ Pay on an order (partial payments, overpayment blocked) |
| Reports: top-selling products, supplier performance, warehouse efficiency, stock summary, sales trend | Reports & Analytics (CSV export, print) |

## AI features (backend/ai.py, page "AI Insights")

| Feature | Technique | Where you see it |
|---|---|---|
| Demand forecasting | **Ridge regression** (scikit-learn) per product on 120 days of daily sales: trend + weekly pattern (sin/cos weekday), recency-weighted, outliers capped, blended with the 4-week average | AI Insights → Demand forecast (chart + 30-day table), dashboard |
| Stockout prediction | Days left = stock ÷ (forecast/day × warehouse demand share learned from past fulfilment) | AI Insights → Stockout prediction, Inventory "AI days left" column, dashboard, sidebar badge |
| AI warehouse selection | Ships from the warehouse that keeps the **most days of cover after the order**; splits use each warehouse's spare stock first | Place Order form (with explanation), every order |
| Smart reorder | Reorder point = lead-time demand + safety stock (z·σ·√L); suggests quantity and best supplier | AI Insights → Smart reorder (one-click create POs), New Purchase Order form "AI suggestion" |
| Auto-reorder | When an order drops stock below the reorder point, a PENDING purchase order is raised automatically (toggle in AI settings) | Toast after placing an order, Purchase Orders |
| Supplier reliability | 0–100 score: 60% completion + 25% fill rate + 15% volume, Bayesian-smoothed | AI Insights → Supplier reliability |
| Anomaly detection | Robust z-score (median / MAD) of order quantity vs that product's history | Warning in Place Order form, AI Insights → Unusual orders |

AI settings (lead time, cover days, service level, auto-reorder) are saved in `backend/ai_settings.json`.

AI API: `GET /api/ai/summary`, `/api/ai/forecast`, `/api/ai/forecast/{product_id}`, `/api/ai/stockout-risk`,
`/api/ai/reorder-suggestions` (`?product_id=&warehouse_id=` for one), `POST /api/ai/reorder-suggestions/apply`,
`GET /api/ai/supplier-scores`, `/api/ai/anomalies`, `GET/PUT /api/ai/settings`, `POST /api/orders/preview`.

### Order flow (sequence diagram)
check_stock → AI warehouse selection → anomaly check → update_stock(-qty) → create_order_record →
auto-reorder check → confirm. If total stock is too low, the order is rejected with the available quantity.
Stock is decremented with an atomic conditional `UPDATE … WHERE quantity >= ?` inside one transaction,
so two simultaneous orders can never oversell.

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| GET/POST | `/api/products` | list / create |
| GET/PUT/DELETE | `/api/products/{id}` | read (with stock per warehouse) / update / delete |
| GET/POST, GET/PUT/DELETE | `/api/warehouses`, `/api/suppliers`, `/api/customers` (+ `/{id}`) | same CRUD pattern |
| GET/POST | `/api/inventory` | list (filter `warehouse_id`, `product_id`) / set quantity |
| PUT/DELETE | `/api/inventory/{id}` | update quantity / remove record |
| POST | `/api/inventory/transfer` | `{product_id, from_warehouse_id, to_warehouse_id, quantity}` |
| GET | `/api/inventory/low-stock?threshold=20` | low-stock alerts |
| GET/POST | `/api/purchase-orders` | list (filter `status`) / create |
| PUT | `/api/purchase-orders/{id}` | edit a pending PO |
| PUT | `/api/purchase-orders/{id}/status` | `{status: COMPLETED or CANCELLED}` |
| DELETE | `/api/purchase-orders/{id}` | delete pending or cancelled PO |
| GET/POST | `/api/orders` | list / place order `{customer_id, product_id, quantity, warehouse_id?}` |
| GET | `/api/orders/{id}` | track order (with payments) |
| PUT | `/api/orders/{id}/status` | `{status: SHIPPED or DELIVERED}` |
| POST | `/api/orders/{id}/cancel` | cancel and restock |
| GET/POST, DELETE | `/api/payments`, `/api/payments/{id}` | payments |
| GET | `/api/reports/dashboard`, `top-products`, `supplier-performance`, `warehouse-efficiency`, `stock-summary`, `sales-trend` | analytics |

Errors return JSON `{"error": "..."}` with status 400 (validation), 404 (not found) or 409 (conflict,
e.g. insufficient stock, duplicate SKU, deleting a product used by orders).

## Hosting the frontend separately (optional)
The Flask server serves the frontend by default. To host `frontend/` elsewhere (e.g. VS Code Live
Server, Netlify), set the API address in `frontend/js/config.js`:
```js
window.API_BASE = 'http://localhost:5000';
```
CORS is enabled on the API.

## Project structure
```
smart-warehouse/
├── frontend/            Presentation tier
│   ├── index.html
│   ├── css/styles.css
│   └── js/  config.js · api.js · ui.js · views.js · app.js
├── backend/             Application tier
│   ├── app.py           Flask REST controllers
│   ├── services.py      Service layer (business logic)
│   ├── dao.py           DAO layer (SQL)
│   ├── models.py        OOP entity classes + validation
│   ├── ai.py            AI engine (scikit-learn)
│   ├── database.py      Connection / transactions / schema (PostgreSQL or SQLite)
│   ├── seed.py          Sample data
│   ├── requirements.txt
│   └── .env.example
├── database/schema.sql  Data tier (Supabase PostgreSQL DDL)
├── tests/             Automated tests (pytest + Playwright)
├── render.yaml        Render deployment blueprint
├── DEPLOY.md          How to put it online
├── run.bat / run.sh
└── README.md
```

## Tests

The `tests/` folder checks every functional requirement through the REST API and then reads the
database to confirm the data really changed. It also opens every page in a headless browser and
runs one full order flow (place order, stock drops, ship, deliver, pay).
Each run uses its own temporary database, so your data is never touched.

```
python -m venv .venv
.venv\Scripts\python -m pip install -r tests\requirements.txt
.venv\Scripts\python -m playwright install chromium
.venv\Scripts\python -X utf8 -m pytest -q
```

Latest results are written to `tests/results.md`. Details are in `tests/README.md`.

## Notes
- Login and role-based access (listed under Future Enhancements in the document) are not included.
- AI predictions are only as good as the history. With a new, empty database they start as simple
  averages ("LOW" confidence) and improve as orders accumulate.
  Add authentication before putting this on the public internet.
- `python app.py` uses Flask's development server. Online it runs on gunicorn (see `render.yaml`).
