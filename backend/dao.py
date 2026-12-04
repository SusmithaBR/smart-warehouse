"""
DAO (Data Access Object) LAYER — the only place that writes SQL.
Every DAO receives an open transaction cursor, so a service can combine
several DAOs inside one atomic transaction.
"""


class BaseDAO:
    table = ""
    pk = ""
    columns = ()

    def __init__(self, cur):
        self.cur = cur

    def find_all(self):
        return self.cur.execute(f"SELECT * FROM {self.table} ORDER BY {self.pk}").fetchall()

    def find_by_id(self, entity_id):
        return self.cur.execute(f"SELECT * FROM {self.table} WHERE {self.pk} = ?", (entity_id,)).fetchone()

    def insert(self, entity):
        data = {c: getattr(entity, c) for c in self.columns}
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        row = self.cur.execute(
            f"INSERT INTO {self.table} ({cols}) VALUES ({marks}) RETURNING *", list(data.values())
        ).fetchone()
        return row

    def update(self, entity_id, entity):
        data = {c: getattr(entity, c) for c in self.columns}
        sets = ", ".join(f"{c} = ?" for c in data)
        return self.cur.execute(
            f"UPDATE {self.table} SET {sets} WHERE {self.pk} = ? RETURNING *",
            list(data.values()) + [entity_id],
        ).fetchone()

    def delete(self, entity_id):
        self.cur.execute(f"DELETE FROM {self.table} WHERE {self.pk} = ?", (entity_id,))
        return self.cur.rowcount > 0

    def count(self):
        return self.cur.execute(f"SELECT COUNT(*) AS n FROM {self.table}").fetchone()["n"]


class ProductDAO(BaseDAO):
    table, pk, columns = "products", "product_id", ("name", "sku", "price")

    def find_all_with_stock(self):
        return self.cur.execute("""
            SELECT p.*, COALESCE(SUM(i.quantity), 0) AS total_stock,
                   COUNT(i.inventory_id) AS warehouse_count
            FROM products p LEFT JOIN inventory i ON i.product_id = p.product_id
            GROUP BY p.product_id, p.name, p.sku, p.price
            ORDER BY p.product_id""").fetchall()

    def find_by_sku(self, sku):
        return self.cur.execute("SELECT * FROM products WHERE sku = ?", (sku,)).fetchone()


class WarehouseDAO(BaseDAO):
    table, pk, columns = "warehouses", "warehouse_id", ("name", "city")

    def find_all_with_stock(self):
        return self.cur.execute("""
            SELECT w.*, COALESCE(SUM(i.quantity), 0) AS total_units,
                   COUNT(i.inventory_id) AS product_lines,
                   COALESCE(SUM(i.quantity * p.price), 0) AS stock_value
            FROM warehouses w
            LEFT JOIN inventory i ON i.warehouse_id = w.warehouse_id
            LEFT JOIN products p ON p.product_id = i.product_id
            GROUP BY w.warehouse_id, w.name, w.city
            ORDER BY w.warehouse_id""").fetchall()


class SupplierDAO(BaseDAO):
    table, pk, columns = "suppliers", "supplier_id", ("name", "contact")


class CustomerDAO(BaseDAO):
    table, pk, columns = "customers", "customer_id", ("name", "contact")

    def find_all_with_orders(self):
        return self.cur.execute("""
            SELECT c.*, COUNT(o.order_id) AS order_count,
                   COALESCE(SUM(CASE WHEN o.status <> 'CANCELLED' THEN o.quantity * p.price ELSE 0 END), 0) AS total_spent
            FROM customers c
            LEFT JOIN customer_orders o ON o.customer_id = c.customer_id
            LEFT JOIN products p ON p.product_id = o.product_id
            GROUP BY c.customer_id, c.name, c.contact
            ORDER BY c.customer_id""").fetchall()


class InventoryDAO(BaseDAO):
    table, pk, columns = "inventory", "inventory_id", ("product_id", "warehouse_id", "quantity")

    _JOINED = """
        SELECT i.inventory_id, i.product_id, i.warehouse_id, i.quantity,
               p.name AS product_name, p.sku, p.price, w.name AS warehouse_name, w.city
        FROM inventory i
        JOIN products p ON p.product_id = i.product_id
        JOIN warehouses w ON w.warehouse_id = i.warehouse_id"""

    def find_all_joined(self, warehouse_id=None, product_id=None):
        sql, params = self._JOINED + " WHERE 1=1", []
        if warehouse_id:
            sql += " AND i.warehouse_id = ?"
            params.append(warehouse_id)
        if product_id:
            sql += " AND i.product_id = ?"
            params.append(product_id)
        return self.cur.execute(sql + " ORDER BY p.name, w.name", params).fetchall()

    def find_low_stock(self, threshold):
        return self.cur.execute(self._JOINED + " WHERE i.quantity < ? ORDER BY i.quantity, p.name",
                                (threshold,)).fetchall()

    def find(self, product_id, warehouse_id):
        return self.cur.execute("SELECT * FROM inventory WHERE product_id = ? AND warehouse_id = ?",
                                (product_id, warehouse_id)).fetchone()

    def stock_by_warehouse(self, product_id):
        return self.cur.execute("""
            SELECT i.warehouse_id, i.quantity, w.name AS warehouse_name, w.city
            FROM inventory i JOIN warehouses w ON w.warehouse_id = i.warehouse_id
            WHERE i.product_id = ? ORDER BY i.quantity DESC, i.warehouse_id""", (product_id,)).fetchall()

    def add_stock(self, product_id, warehouse_id, qty):
        """Increase stock, creating the inventory row if it does not exist."""
        if self.find(product_id, warehouse_id):
            self.cur.execute("UPDATE inventory SET quantity = quantity + ? WHERE product_id = ? AND warehouse_id = ?",
                             (qty, product_id, warehouse_id))
        else:
            self.cur.execute("INSERT INTO inventory (product_id, warehouse_id, quantity) VALUES (?, ?, ?)",
                             (product_id, warehouse_id, qty))

    def remove_stock(self, product_id, warehouse_id, qty):
        """Atomic conditional decrement — returns False if not enough stock."""
        self.cur.execute("""UPDATE inventory SET quantity = quantity - ?
                            WHERE product_id = ? AND warehouse_id = ? AND quantity >= ?""",
                         (qty, product_id, warehouse_id, qty))
        return self.cur.rowcount == 1

    def set_quantity(self, product_id, warehouse_id, qty):
        if self.find(product_id, warehouse_id):
            self.cur.execute("UPDATE inventory SET quantity = ? WHERE product_id = ? AND warehouse_id = ?",
                             (qty, product_id, warehouse_id))
        else:
            self.cur.execute("INSERT INTO inventory (product_id, warehouse_id, quantity) VALUES (?, ?, ?)",
                             (product_id, warehouse_id, qty))
        return self.find(product_id, warehouse_id)


class PurchaseOrderDAO(BaseDAO):
    table, pk = "purchase_orders", "order_id"
    columns = ("supplier_id", "warehouse_id", "product_id", "quantity", "order_date", "status")

    def find_all_joined(self, status=None):
        sql = """
            SELECT po.*, s.name AS supplier_name, w.name AS warehouse_name, p.name AS product_name,
                   p.sku, p.price, po.quantity * p.price AS total_cost
            FROM purchase_orders po
            JOIN suppliers s ON s.supplier_id = po.supplier_id
            JOIN warehouses w ON w.warehouse_id = po.warehouse_id
            JOIN products p ON p.product_id = po.product_id"""
        params = []
        if status:
            sql += " WHERE po.status = ?"
            params.append(status)
        return self.cur.execute(sql + " ORDER BY po.order_id DESC", params).fetchall()

    def set_status(self, order_id, status):
        self.cur.execute("UPDATE purchase_orders SET status = ? WHERE order_id = ?", (status, order_id))

    def change_status(self, order_id, from_statuses, to_status):
        """Atomic status change: only succeeds if the PO is still in one of from_statuses.
        Two simultaneous requests can never both pass, so stock is received only once."""
        marks = ", ".join("?" for _ in from_statuses)
        self.cur.execute(f"UPDATE purchase_orders SET status = ? WHERE order_id = ? AND status IN ({marks})",
                         (to_status, order_id, *from_statuses))
        return self.cur.rowcount == 1


class CustomerOrderDAO(BaseDAO):
    table, pk = "customer_orders", "order_id"
    columns = ("customer_id", "product_id", "warehouse_id", "quantity", "order_date", "status")

    _JOINED = """
        SELECT o.*, c.name AS customer_name, p.name AS product_name, p.sku, p.price,
               w.name AS warehouse_name, w.city AS warehouse_city,
               o.quantity * p.price AS total_amount,
               COALESCE((SELECT SUM(pay.amount) FROM payments pay WHERE pay.order_id = o.order_id), 0) AS amount_paid
        FROM customer_orders o
        LEFT JOIN customers c ON c.customer_id = o.customer_id
        JOIN products p ON p.product_id = o.product_id
        JOIN warehouses w ON w.warehouse_id = o.warehouse_id"""

    def find_all_joined(self, status=None, customer_id=None):
        sql, params = self._JOINED + " WHERE 1=1", []
        if status:
            sql += " AND o.status = ?"
            params.append(status)
        if customer_id:
            sql += " AND o.customer_id = ?"
            params.append(customer_id)
        return self.cur.execute(sql + " ORDER BY o.order_id DESC", params).fetchall()

    def find_joined(self, order_id):
        return self.cur.execute(self._JOINED + " WHERE o.order_id = ?", (order_id,)).fetchone()

    def set_status(self, order_id, status):
        self.cur.execute("UPDATE customer_orders SET status = ? WHERE order_id = ?", (status, order_id))

    def change_status(self, order_id, from_statuses, to_status):
        """Atomic status change: only succeeds if the order is still in one of from_statuses."""
        marks = ", ".join("?" for _ in from_statuses)
        self.cur.execute(f"UPDATE customer_orders SET status = ? WHERE order_id = ? AND status IN ({marks})",
                         (to_status, order_id, *from_statuses))
        return self.cur.rowcount == 1

    def lock(self, order_id):
        """Take a write lock on the order (row lock on PostgreSQL, write lock on SQLite) so that
        checks made after this call, such as the balance due, cannot be raced by another request."""
        self.cur.execute("UPDATE customer_orders SET status = status WHERE order_id = ?", (order_id,))
        return self.cur.rowcount == 1

    def find_active(self):
        return self.cur.execute("""SELECT order_id, customer_id, product_id, warehouse_id, quantity, order_date, status
                                   FROM customer_orders WHERE status <> 'CANCELLED'""").fetchall()


class PaymentDAO(BaseDAO):
    table, pk, columns = "payments", "payment_id", ("order_id", "amount", "payment_date", "method")

    def find_all_joined(self):
        return self.cur.execute("""
            SELECT pay.*, c.name AS customer_name, p.name AS product_name, o.status AS order_status
            FROM payments pay
            JOIN customer_orders o ON o.order_id = pay.order_id
            LEFT JOIN customers c ON c.customer_id = o.customer_id
            JOIN products p ON p.product_id = o.product_id
            ORDER BY pay.payment_id DESC""").fetchall()

    def total_paid(self, order_id):
        return self.cur.execute("SELECT COALESCE(SUM(amount), 0) AS t FROM payments WHERE order_id = ?",
                                (order_id,)).fetchone()["t"]


class ReportDAO(BaseDAO):
    def kpis(self, threshold):
        """Headline figures for the dashboard."""
        return {
            "total_units": self.scalar("SELECT COALESCE(SUM(quantity),0) FROM inventory"),
            "stock_value": round(self.scalar("""SELECT COALESCE(SUM(i.quantity * p.price),0) FROM inventory i
                                                JOIN products p ON p.product_id = i.product_id"""), 2),
            "revenue": round(self.scalar("""SELECT COALESCE(SUM(o.quantity * p.price),0) FROM customer_orders o
                                            JOIN products p ON p.product_id = o.product_id
                                            WHERE o.status <> 'CANCELLED'"""), 2),
            "payments_received": round(self.scalar("SELECT COALESCE(SUM(amount),0) FROM payments"), 2),
            "pending_pos": self.scalar("SELECT COUNT(*) FROM purchase_orders WHERE status = 'PENDING'"),
            "open_orders": self.scalar("SELECT COUNT(*) FROM customer_orders WHERE status IN ('PLACED','SHIPPED')"),
            "low_stock": self.scalar("SELECT COUNT(*) FROM inventory WHERE quantity < ?", (threshold,)),
        }

    def top_products(self, limit):
        return self.cur.execute("""
            SELECT p.product_id, p.name, p.sku, SUM(o.quantity) AS units_sold,
                   SUM(o.quantity * p.price) AS revenue, COUNT(o.order_id) AS orders
            FROM customer_orders o JOIN products p ON p.product_id = o.product_id
            WHERE o.status <> 'CANCELLED'
            GROUP BY p.product_id, p.name, p.sku
            ORDER BY units_sold DESC LIMIT ?""", (limit,)).fetchall()

    def supplier_performance(self):
        return self.cur.execute("""
            SELECT s.supplier_id, s.name, s.contact,
                   COUNT(po.order_id) AS total_orders,
                   SUM(CASE WHEN po.status = 'COMPLETED' THEN 1 ELSE 0 END) AS completed,
                   SUM(CASE WHEN po.status = 'PENDING' THEN 1 ELSE 0 END) AS pending,
                   SUM(CASE WHEN po.status = 'CANCELLED' THEN 1 ELSE 0 END) AS cancelled,
                   COALESCE(SUM(po.quantity), 0) AS units_ordered,
                   COALESCE(SUM(CASE WHEN po.status = 'COMPLETED' THEN po.quantity ELSE 0 END), 0) AS units_received,
                   COALESCE(SUM(CASE WHEN po.status = 'COMPLETED' THEN po.quantity * p.price ELSE 0 END), 0) AS value_received
            FROM suppliers s
            LEFT JOIN purchase_orders po ON po.supplier_id = s.supplier_id
            LEFT JOIN products p ON p.product_id = po.product_id
            GROUP BY s.supplier_id, s.name, s.contact
            ORDER BY s.supplier_id""").fetchall()

    def warehouse_efficiency(self):
        return self.cur.execute("""
            SELECT w.warehouse_id, w.name, w.city,
                   COALESCE((SELECT SUM(quantity) FROM inventory i WHERE i.warehouse_id = w.warehouse_id), 0) AS stock_on_hand,
                   COALESCE((SELECT COUNT(*) FROM customer_orders o WHERE o.warehouse_id = w.warehouse_id AND o.status <> 'CANCELLED'), 0) AS orders_handled,
                   COALESCE((SELECT COUNT(*) FROM customer_orders o WHERE o.warehouse_id = w.warehouse_id AND o.status = 'DELIVERED'), 0) AS orders_delivered,
                   COALESCE((SELECT SUM(o.quantity) FROM customer_orders o WHERE o.warehouse_id = w.warehouse_id AND o.status <> 'CANCELLED'), 0) AS units_shipped,
                   COALESCE((SELECT SUM(o.quantity * p.price) FROM customer_orders o JOIN products p ON p.product_id = o.product_id
                             WHERE o.warehouse_id = w.warehouse_id AND o.status <> 'CANCELLED'), 0) AS revenue,
                   COALESCE((SELECT SUM(quantity) FROM purchase_orders po WHERE po.warehouse_id = w.warehouse_id AND po.status = 'COMPLETED'), 0) AS units_received
            FROM warehouses w ORDER BY w.warehouse_id""").fetchall()

    def stock_summary(self):
        return self.cur.execute("""
            SELECT p.product_id, p.name, p.sku, p.price,
                   COALESCE(SUM(i.quantity), 0) AS total_stock,
                   COALESCE(SUM(i.quantity), 0) * p.price AS stock_value,
                   COUNT(i.inventory_id) AS warehouses
            FROM products p LEFT JOIN inventory i ON i.product_id = p.product_id
            GROUP BY p.product_id, p.name, p.sku, p.price
            ORDER BY total_stock""").fetchall()

    def orders_since(self, since):
        return self.cur.execute("""
            SELECT o.order_date, o.quantity, o.quantity * p.price AS amount
            FROM customer_orders o JOIN products p ON p.product_id = o.product_id
            WHERE o.status <> 'CANCELLED' AND o.order_date >= ?""", (since,)).fetchall()

    def status_counts(self, table):
        return self.cur.execute(f"SELECT status, COUNT(*) AS n FROM {table} GROUP BY status").fetchall()

    def payment_methods(self):
        return self.cur.execute("""SELECT method, COUNT(*) AS payments, SUM(amount) AS total
                                   FROM payments GROUP BY method ORDER BY total DESC""").fetchall()

    def scalar(self, sql, params=()):
        row = self.cur.execute(sql, params).fetchone()
        return list(row.values())[0] if row else 0
