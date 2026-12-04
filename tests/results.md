# Test results (SQLite)

Passed: 52, Failed: 0, Skipped: 1

| Test ID | Requirement | Expected | Actual | Result |
|---|---|---|---|---|
| TC1.1 | Add a product (name, SKU, price) | 201, product stored in DB and shown in list | 201, row 26 saved (SKU stored upper-case as TC11-95226451), listed | PASS |
| TC1.2 | Edit product name/price | 200, new name and price saved in DB | 200, DB shows Renamed / 75.25 | PASS |
| TC1.3 | Delete product (unused vs used by orders) | Unused: removed. Used by an order: 409 with clear message, row kept | Unused deleted (then 404); used -> 409 'This product is used by existing orders and cannot be deleted', row kept | PASS |
| TC1.4 | View all products + validation | List matches DB; duplicate SKU 409; negative price 400; missing name 400; nothing inserted | list=27 rows = DB; dup=409 'A product with this SKU already exists', neg=400, no name=400; count unchanged | PASS |
| TC2.1 | Add / edit / delete warehouses; list shows units, product lines, stock value | CRUD saved in DB; list figures equal DB totals | create/edit/delete saved; list shows 11 units, 2 lines, value 80.0; all warehouses match DB | PASS |
| TC2.2 | Track stock per warehouse (GET /api/warehouses/{id}) | Stock list equals that warehouse's inventory rows | every warehouse's stock list equals its inventory rows | PASS |
| TC2.3 | Transfer stock between warehouses | Source decreases and destination increases by the same amount | 30/5 -> 18/17 after moving 12; system total unchanged; new destination row created (3) | PASS |
| TC2.4 | Invalid transfers | Too much: 409 and no change. Same source/destination: 400 | 9 of 8 -> 409 'Only 8 units of Test Product E9FF0D7A available in Test WH 1BADF79A', stock still 8/2; same warehouse -> 400 | PASS |
| TC3.1 | Update an inventory quantity | New quantity saved; negative quantity 400 and unchanged | 10 -> 42 saved; -3 -> 400 'Quantity must be at least 0', still 42 | PASS |
| TC3.2 | Low-stock alerts | Only items below threshold returned; threshold changes the result | alert counts by threshold {3: 9, 6: 23, 20: 32, 50: 46} all match DB; test item (qty 5) appears only when threshold > 5 | PASS |
| TC3.3 | Real-time inventory across all warehouses | GET /api/inventory equals the inventory table after each operation | API view equals DB after set stock, order and transfer (product now 11 + 5) | PASS |
| TC4.1 | Add / edit / delete suppliers | Each change saved in DB | create, edit, delete reflected in DB; empty name -> 400 | PASS |
| TC4.2 | Create and edit a purchase order | New PO is PENDING; pending PO edit saved | PO saved as PENDING qty 25; edited to 40 | PASS |
| TC4.3 | Receive a PO (mark COMPLETED) | Stock rises by PO quantity; inventory row created if missing | 10 + 15 = 25 after receiving; new warehouse row created with 9 | PASS |
| TC4.4 | Cancel PO; changes to non-pending POs | Cancel: no stock change. Completing/editing a non-pending PO: 409 | cancel left stock at 10; complete-after-cancel 409; edit/re-complete of COMPLETED 409 (stock stays 15, no double receive); deleting COMPLETED 409 | PASS |
| TC4.5 | Receive the same PO twice at once | Stock rises by the PO quantity exactly once | 6 simultaneous 'Receive' -> {200: 1, 409: 5}, stock added 50 | PASS |
| TC5.1 | Place an order | 201 confirmation; row saved as PLACED with the customer linked | 201 'Order confirmed — fulfilled from Test WH A1CEFBDB', order 722 PLACED, customer 20 linked, total 60 | PASS |
| TC5.2 | Automatic best-warehouse selection | Chosen warehouse can fulfil the full quantity; response explains why | stock 10/50/30, order 20 -> warehouse with 50 chosen; reason: 'Test WH A50C4CB2 keeps enough stock (no predicted demand there) after this order, versus — at Test WH AADDC38C.' | PASS |
| TC5.3 | Inventory reduced after an order | Stock drops by exactly the ordered quantity | 37 -> 28 after ordering 9; whole-system total down by exactly 9 | PASS |
| TC5.4 | Order split across warehouses | Quantity > any single warehouse but <= total: split, quantities add up, stock reduced correctly | stock 10/15/20, order 40 -> 3 order rows [5, 15, 20], stock left [5, 0, 0], total 400 | PASS |
| TC5.5 | Quantity larger than total stock | 409; no stock change and no order/PO rows (transaction rolled back) | 11 of 10 -> 409 'Insufficient stock: 10 units of Test Product 45D2A702 available across all warehouses'; inventory and order/PO/payment counts unchanged; manual warehouse with too little -> 409 | PASS |
| TC5.6 | Track order status | PLACED->SHIPPED->DELIVERED works; invalid jumps 409 | PLACED->SHIPPED->DELIVERED saved; DELIVERED->SHIPPED 409 'Cannot change order from DELIVERED to SHIPPED'; PLACED->PLACED 409; unknown status 400 | PASS |
| TC5.7 | Cancel an order | Cancelling PLACED returns stock; cancelling SHIPPED 409 | 10 -> 6 -> back to 10 on cancel; second cancel 409 (no double restock); cancel SHIPPED 409, stock 8 | PASS |
| TC5.8 | Concurrency: simultaneous orders for the last units | Stock never below 0; successful orders = units available; no server errors | 12 buyers for 5 units -> statuses {201: 5, 409: 7}, stock left 0, units ordered 5 | PASS |
| TC5.9 | Cancel the same order twice at once | Stock is returned exactly once | 6 simultaneous 'Cancel' -> {200: 1, 409: 5}, stock 10 (should be back to 10) | PASS |
| TC6.1 | Top-selling products | Units, revenue and order counts equal a direct DB calculation, sorted | 31 products, all match DB; #1 Cardboard Box Large with 475 units; limit works | PASS |
| TC6.2 | Supplier performance | Completed / pending / cancelled counts equal purchase_orders | 11 suppliers; completed/pending/cancelled/total all match DB | PASS |
| TC6.3 | Warehouse efficiency | Orders handled/delivered and stock on hand equal the DB | 38 warehouses; handled, delivered, stock on hand all match DB | PASS |
| TC6.4 | Stock summary and sales trend | Totals equal the DB | stock summary total 4898 = DB; 30-day trend 1168 units / 210 orders = DB | PASS |
| TC7.1 | All 8 tables with columns, PKs, FKs, UNIQUE(product, warehouse) | Schema matches Section 9 design | 8 tables, columns/PKs/FKs as designed (SQLite); DB rejects duplicate (product, warehouse), unknown product FK and negative stock | PASS |
| TC7.2 | Data persists after restarting the server | Product created before restart is still there after restart | real server stopped and started again: product PERSIST-7075755F still there, 21 products both times (no re-seed) | PASS |
| TC7.3 | Same suite on PostgreSQL | All tests pass with DATABASE_URL pointing to PostgreSQL | Skipped: No PostgreSQL available here (no Docker, no local server). Run with TEST_DATABASE_URL=postgresql://... to cover it. | SKIP |
| TC8.1 | Create / Read / Update / Delete for every entity via the API | Each operation reflected in the DB for all 8 entities | full CRUD for products, warehouses, suppliers, customers, inventory, purchase_orders; customer_orders: create/read/status update/cancel, DELETE returns 405 (no hard delete, by design); payments: create/read/delete, PUT returns 405 (no edit) | PASS |
| TC8.2 | Layering routes -> services -> dao -> database; models are classes | app.py uses services only; no SQL outside dao.py/database.py; entities are classes | imports follow app -> services -> dao -> database; 8 entity dataclasses; SQL outside dao.py: none | PASS |
| TC9.1 | Record payments | Partial payments tracked; overpayment 400; cancelled order 409 | 100 + 150 = 250 of 300 tracked; 51 more -> 400 'Amount exceeds balance due (₹50.00)'; bad method/zero -> 400; paid to 300 then extra -> 409; cancelled order -> 409 | PASS |
| TC9.2 | Pay the full balance twice at once | Total paid never exceeds the order total | 6 simultaneous payments of 100 on a 100 order -> {201: 1, 409: 5}, total paid 100.0 | PASS |
| TC10.1 | AI endpoints return sensible values | All 200; values in valid ranges and consistent with DB | 6 endpoints 200; 20 forecasts, 78 risk rows, 10 reorder suggestions, 6 supplier scores 0-100, 3 anomalies (seeded bulk orders) | PASS |
| TC10.2 | Order preview flags an unusual quantity | anomaly=true for a huge quantity; nothing saved | qty 2 normal; qty 200 flagged: 'Unusual order: 200 units is 33.3× the typical order of 6 (95% of past orders were ≤ 10). Please double-check.'; no rows changed | PASS |
| TC10.3 | Auto-reorder on low stock | With auto-reorder ON, an order dropping stock below the reorder point creates a PENDING PO | reorder point 19.6; stock set to 23, order 6 -> stock 17; PENDING PO #76 for 40 units created; no duplicate on next order | PASS |
| TC10.4 | Apply reorder suggestions | Selected suggestions become PENDING purchase orders | 2 PENDING POs created matching the suggestions; they drop off the suggestion list; empty list -> 400 | PASS |
| TC11.0 | Frontend uses the server that serves it | With the backend on a port other than 5000, all /api calls go to that same server | page served from http://127.0.0.1:61527; 5 API calls, sent to other servers: none | PASS |
| TC11.1 | UI page #/dashboard | Page renders with data, no JS errors | title 'Dashboard', 8 table rows, 15 panels, JS errors: 0 | PASS |
| TC11.2 | UI page #/products | Page renders with data, no JS errors | title 'Products', 20 table rows, 1 panels, JS errors: 0 | PASS |
| TC11.3 | UI page #/warehouses | Page renders with data, no JS errors | title 'Warehouses', 0 table rows, 6 panels, JS errors: 0 | PASS |
| TC11.4 | UI page #/inventory | Page renders with data, no JS errors | title 'Inventory', 78 table rows, 1 panels, JS errors: 0 | PASS |
| TC11.5 | UI page #/suppliers | Page renders with data, no JS errors | title 'Suppliers', 6 table rows, 1 panels, JS errors: 0 | PASS |
| TC11.6 | UI page #/purchase-orders | Page renders with data, no JS errors | title 'Purchase Orders', 75 table rows, 1 panels, JS errors: 0 | PASS |
| TC11.7 | UI page #/customers | Page renders with data, no JS errors | title 'Customers', 12 table rows, 1 panels, JS errors: 0 | PASS |
| TC11.8 | UI page #/orders | Page renders with data, no JS errors | title 'Customer Orders', 714 table rows, 1 panels, JS errors: 0 | PASS |
| TC11.9 | UI page #/payments | Page renders with data, no JS errors | title 'Payments', 661 table rows, 5 panels, JS errors: 0 | PASS |
| TC11.10 | UI page #/ai | Page renders with data, no JS errors | title 'AI Insights', 78 table rows, 5 panels, JS errors: 0 | PASS |
| TC11.11 | UI page #/reports | Page renders with data, no JS errors | title 'Reports & Analytics', 20 table rows, 2 panels, JS errors: 0 | PASS |
| TC11.12 | Full UI flow | Place order -> stock drops in Inventory -> ship -> deliver -> pay, all saved | order #715 placed in UI (AI preview shown), Inventory page shows 22 of 25, shipped, delivered, paid 600 by UPI; DB agrees; JS errors: 0 | PASS |
