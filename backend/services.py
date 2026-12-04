"""
SERVICE LAYER — business logic.
Validates input, coordinates several DAOs inside one transaction,
and never writes SQL itself.
"""
from collections import OrderedDict
from datetime import datetime, timedelta

from database import db, IntegrityViolation
from dao import (ProductDAO, WarehouseDAO, SupplierDAO, CustomerDAO, InventoryDAO,
                 PurchaseOrderDAO, CustomerOrderDAO, PaymentDAO, ReportDAO)
from ai import AIEngine, load_settings, save_settings
from models import (Product, Warehouse, Supplier, Customer, InventoryItem, PurchaseOrder,
                    CustomerOrder, Payment, ValidationError, NotFoundError, ConflictError,
                    ORDER_STATUSES, PO_STATUSES, _int)

DEFAULT_LOW_STOCK = 20


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _require(row, what):
    if not row:
        raise NotFoundError(f"{what} not found")
    return row


class CrudService:
    """Generic Create/Read/Update/Delete for simple master-data entities."""
    dao_cls = None
    model_cls = None
    label = ""

    def list(self):
        with db.transaction() as cur:
            return self.dao_cls(cur).find_all()

    def get(self, entity_id):
        with db.transaction() as cur:
            return _require(self.dao_cls(cur).find_by_id(entity_id), self.label)

    def create(self, data):
        entity = self.model_cls.from_dict(data)
        try:
            with db.transaction() as cur:
                return self.dao_cls(cur).insert(entity)
        except IntegrityViolation as e:
            raise ConflictError(self._conflict_msg(e))

    def update(self, entity_id, data):
        entity = self.model_cls.from_dict(data)
        try:
            with db.transaction() as cur:
                return _require(self.dao_cls(cur).update(entity_id, entity), self.label)
        except IntegrityViolation as e:
            raise ConflictError(self._conflict_msg(e))

    def delete(self, entity_id):
        try:
            with db.transaction() as cur:
                if not self.dao_cls(cur).delete(entity_id):
                    raise NotFoundError(f"{self.label} not found")
        except IntegrityViolation:
            raise ConflictError(f"This {self.label.lower()} is used by existing orders and cannot be deleted")

    def _conflict_msg(self, e):
        return f"Could not save {self.label.lower()}: {e}"


class ProductService(CrudService):
    dao_cls, model_cls, label = ProductDAO, Product, "Product"

    def list(self):
        with db.transaction() as cur:
            return ProductDAO(cur).find_all_with_stock()

    def get(self, product_id):
        with db.transaction() as cur:
            product = _require(ProductDAO(cur).find_by_id(product_id), "Product")
            product["stock"] = InventoryDAO(cur).stock_by_warehouse(product_id)
            return product

    def _conflict_msg(self, e):
        return "A product with this SKU already exists" if "sku" in str(e).lower() or "unique" in str(e).lower() \
            else super()._conflict_msg(e)


class WarehouseService(CrudService):
    dao_cls, model_cls, label = WarehouseDAO, Warehouse, "Warehouse"

    def list(self):
        with db.transaction() as cur:
            return WarehouseDAO(cur).find_all_with_stock()

    def get(self, warehouse_id):
        with db.transaction() as cur:
            wh = _require(WarehouseDAO(cur).find_by_id(warehouse_id), "Warehouse")
            wh["stock"] = InventoryDAO(cur).find_all_joined(warehouse_id=warehouse_id)
            return wh


class SupplierService(CrudService):
    dao_cls, model_cls, label = SupplierDAO, Supplier, "Supplier"


class CustomerService(CrudService):
    dao_cls, model_cls, label = CustomerDAO, Customer, "Customer"

    def list(self):
        with db.transaction() as cur:
            return CustomerDAO(cur).find_all_with_orders()


class InventoryService:
    def list(self, warehouse_id=None, product_id=None):
        with db.transaction() as cur:
            return InventoryDAO(cur).find_all_joined(warehouse_id, product_id)

    def set_stock(self, data):
        """Create or overwrite the quantity of a product in a warehouse."""
        item = InventoryItem.from_dict(data)
        with db.transaction() as cur:
            _require(ProductDAO(cur).find_by_id(item.product_id), "Product")
            _require(WarehouseDAO(cur).find_by_id(item.warehouse_id), "Warehouse")
            return InventoryDAO(cur).set_quantity(item.product_id, item.warehouse_id, item.quantity)

    def update_quantity(self, inventory_id, data):
        qty = _int(data, "quantity", "Quantity", 0)
        with db.transaction() as cur:
            dao = InventoryDAO(cur)
            row = _require(dao.find_by_id(inventory_id), "Inventory record")
            return dao.set_quantity(row["product_id"], row["warehouse_id"], qty)

    def delete(self, inventory_id):
        with db.transaction() as cur:
            if not InventoryDAO(cur).delete(inventory_id):
                raise NotFoundError("Inventory record not found")

    def transfer(self, data):
        """Move stock between two warehouses atomically."""
        product_id = _int(data, "product_id", "Product")
        src = _int(data, "from_warehouse_id", "Source warehouse")
        dst = _int(data, "to_warehouse_id", "Destination warehouse")
        qty = _int(data, "quantity", "Quantity", 1)
        if src == dst:
            raise ValidationError("Source and destination warehouses must be different")
        with db.transaction() as cur:
            inv, wh = InventoryDAO(cur), WarehouseDAO(cur)
            product = _require(ProductDAO(cur).find_by_id(product_id), "Product")
            src_wh = _require(wh.find_by_id(src), "Source warehouse")
            dst_wh = _require(wh.find_by_id(dst), "Destination warehouse")
            if not inv.remove_stock(product_id, src, qty):
                have = (inv.find(product_id, src) or {}).get("quantity", 0)
                raise ConflictError(f"Only {have} units of {product['name']} available in {src_wh['name']}")
            inv.add_stock(product_id, dst, qty)
            return {"message": f"Transferred {qty} × {product['name']} from {src_wh['name']} to {dst_wh['name']}",
                    "source": inv.find(product_id, src), "destination": inv.find(product_id, dst)}

    def low_stock(self, threshold=DEFAULT_LOW_STOCK):
        with db.transaction() as cur:
            return InventoryDAO(cur).find_low_stock(threshold)


class PurchaseOrderService:
    def list(self, status=None):
        with db.transaction() as cur:
            return PurchaseOrderDAO(cur).find_all_joined(status)

    def create(self, data):
        po = PurchaseOrder.from_dict(data)
        po.order_date, po.status = now(), "PENDING"
        with db.transaction() as cur:
            _require(SupplierDAO(cur).find_by_id(po.supplier_id), "Supplier")
            _require(WarehouseDAO(cur).find_by_id(po.warehouse_id), "Warehouse")
            _require(ProductDAO(cur).find_by_id(po.product_id), "Product")
            return PurchaseOrderDAO(cur).insert(po)

    def update(self, order_id, data):
        """Edit a PENDING purchase order (supplier, warehouse, product, quantity)."""
        po = PurchaseOrder.from_dict(data)
        with db.transaction() as cur:
            dao = PurchaseOrderDAO(cur)
            existing = _require(dao.find_by_id(order_id), "Purchase order")
            if existing["status"] != "PENDING":
                raise ConflictError("Only PENDING purchase orders can be edited")
            po.order_date, po.status = existing["order_date"], "PENDING"
            return dao.update(order_id, po)

    def set_status(self, order_id, status):
        status = (status or "").upper()
        if status not in PO_STATUSES:
            raise ValidationError(f"Status must be one of {', '.join(PO_STATUSES)}")
        with db.transaction() as cur:
            dao = PurchaseOrderDAO(cur)
            po = _require(dao.find_by_id(order_id), "Purchase order")
            # change the status first and only if it is still PENDING, so the same PO
            # can never be received twice by simultaneous requests
            if not dao.change_status(order_id, ("PENDING",), status):
                raise ConflictError(f"Purchase order is already {dao.find_by_id(order_id)['status']}")
            if status == "COMPLETED":  # goods received -> restock the warehouse
                InventoryDAO(cur).add_stock(po["product_id"], po["warehouse_id"], po["quantity"])
            return dao.find_by_id(order_id)

    def delete(self, order_id):
        with db.transaction() as cur:
            dao = PurchaseOrderDAO(cur)
            po = _require(dao.find_by_id(order_id), "Purchase order")
            if po["status"] == "COMPLETED":
                raise ConflictError("Completed purchase orders are kept for supplier reports and cannot be deleted")
            dao.delete(order_id)


class OrderService:
    """Customer order processing (Section 8.4 sequence diagram)."""

    def list(self, status=None, customer_id=None):
        with db.transaction() as cur:
            return CustomerOrderDAO(cur).find_all_joined(status, customer_id)

    def get(self, order_id):
        with db.transaction() as cur:
            order = _require(CustomerOrderDAO(cur).find_joined(order_id), "Order")
            order["payments"] = [p for p in PaymentDAO(cur).find_all_joined() if p["order_id"] == order_id]
            return order

    def preview(self, data):
        """Live AI preview for the order form (no changes are saved)."""
        product_id = _int(data, "product_id", "Product")
        qty = _int(data, "quantity", "Quantity", 1)
        manual_wh = _int(data, "warehouse_id", "Warehouse", required=False)
        with db.transaction() as cur:
            product = _require(ProductDAO(cur).find_by_id(product_id), "Product")
            ai = AIEngine(cur)
            stock = InventoryDAO(cur).stock_by_warehouse(product_id)
            plan, reason, options = ai.plan_fulfillment(product_id, qty, stock)
            if manual_wh:
                have = next((r["quantity"] for r in stock if r["warehouse_id"] == manual_wh), 0)
                plan = [(manual_wh, qty)] if have >= qty else None
                reason = "Warehouse chosen manually." if plan else f"Selected warehouse only has {have} units."
            after = []
            for wh_id, part in plan or []:
                left = next(r["quantity"] for r in stock if r["warehouse_id"] == wh_id) - part
                dl = ai.days_left(product_id, wh_id, left)
                after.append({"warehouse_id": wh_id, "warehouse_name": ai.warehouses[wh_id]["name"],
                              "quantity": part, "stock_after": left, "days_left_after": dl,
                              "risk_after": ai.risk_level(dl, left)})
            return {"ok": plan is not None, "plan": after, "reason": reason, "options": options,
                    "anomaly": ai.check_quantity(product_id, qty),
                    "total_amount": round(qty * product["price"], 2)}

    def place_order(self, data):
        product_id = _int(data, "product_id", "Product")
        qty = _int(data, "quantity", "Quantity", 1)
        customer_id = _int(data, "customer_id", "Customer")
        manual_wh = _int(data, "warehouse_id", "Warehouse", required=False)
        with db.transaction() as cur:
            inv, orders = InventoryDAO(cur), CustomerOrderDAO(cur)
            product = _require(ProductDAO(cur).find_by_id(product_id), "Product")
            _require(CustomerDAO(cur).find_by_id(customer_id), "Customer")
            ai = AIEngine(cur)

            # check_stock(product_id)
            stock = inv.stock_by_warehouse(product_id)
            if manual_wh:
                have = next((r["quantity"] for r in stock if r["warehouse_id"] == manual_wh), 0)
                if have < qty:
                    raise ConflictError(f"Selected warehouse only has {have} units of {product['name']}")
                plan, reason = [(manual_wh, qty)], "Warehouse chosen manually."
            else:
                plan, reason, _ = ai.plan_fulfillment(product_id, qty, stock)   # AI warehouse selection
                if plan is None:
                    total = sum(r["quantity"] for r in stock)
                    raise ConflictError(f"Insufficient stock: {total} units of {product['name']} available across all warehouses")
            anomaly = ai.check_quantity(product_id, qty)

            created, ts = [], now()
            for wh_id, part in plan:
                if not inv.remove_stock(product_id, wh_id, part):  # update_stock(-qty)
                    raise ConflictError("Stock changed while placing the order, please retry")
                row = orders.insert(CustomerOrder(customer_id, product_id, wh_id, part, ts, "PLACED"))
                created.append(orders.find_joined(row["order_id"]))

            # AI auto-reorder: raise a PENDING purchase order if stock fell below the reorder point
            auto_pos = []
            if ai.settings["auto_reorder"]:
                for wh_id, _part in plan:
                    left = (inv.find(product_id, wh_id) or {}).get("quantity", 0)
                    sug = ai.reorder_for(product_id, wh_id, left)
                    if sug["needs_reorder"] and sug["pending_po"] == 0 and sug["supplier_id"]:
                        po = PurchaseOrderDAO(cur).insert(PurchaseOrder(
                            sug["supplier_id"], wh_id, product_id, sug["suggested_qty"], ts, "PENDING"))
                        auto_pos.append({"order_id": po["order_id"], "quantity": sug["suggested_qty"],
                                         "supplier_name": sug["supplier_name"],
                                         "warehouse_name": sug["warehouse_name"], "reason": sug["reason"]})

            total = round(sum(o["total_amount"] for o in created), 2)
            split = len(created) > 1
            msg = (f"Order confirmed — split across {len(created)} warehouses" if split
                   else f"Order confirmed — fulfilled from {created[0]['warehouse_name']}")
            return {"message": msg, "orders": created, "total_amount": total, "split": split,
                    "ai_reason": reason, "anomaly": anomaly, "auto_purchase_orders": auto_pos}

    def update_status(self, order_id, status):
        status = (status or "").upper()
        if status not in ORDER_STATUSES:
            raise ValidationError(f"Status must be one of {', '.join(ORDER_STATUSES)}")
        if status == "CANCELLED":
            return self.cancel(order_id)
        allowed_from = {"SHIPPED": ("PLACED",), "DELIVERED": ("PLACED", "SHIPPED")}.get(status, ())
        with db.transaction() as cur:
            dao = CustomerOrderDAO(cur)
            _require(dao.find_by_id(order_id), "Order")
            if not allowed_from or not dao.change_status(order_id, allowed_from, status):
                current = dao.find_by_id(order_id)["status"]
                raise ConflictError(f"Cannot change order from {current} to {status}")
            return dao.find_joined(order_id)

    def cancel(self, order_id):
        with db.transaction() as cur:
            dao = CustomerOrderDAO(cur)
            order = _require(dao.find_by_id(order_id), "Order")
            # mark it cancelled only if it is still PLACED, then return the stock;
            # a second simultaneous cancel finds nothing to change and restocks nothing
            if not dao.change_status(order_id, ("PLACED",), "CANCELLED"):
                current = dao.find_by_id(order_id)["status"]
                raise ConflictError(f"Only PLACED orders can be cancelled (this one is {current})")
            InventoryDAO(cur).add_stock(order["product_id"], order["warehouse_id"], order["quantity"])
            return dao.find_joined(order_id)


class PaymentService:
    def list(self):
        with db.transaction() as cur:
            return PaymentDAO(cur).find_all_joined()

    def create(self, data):
        pay = Payment.from_dict(data)
        pay.payment_date = now()
        with db.transaction() as cur:
            # lock the order before reading the balance, so two payments at the same
            # moment are checked one after the other and can't overpay together
            CustomerOrderDAO(cur).lock(pay.order_id)
            order = _require(CustomerOrderDAO(cur).find_joined(pay.order_id), "Order")
            if order["status"] == "CANCELLED":
                raise ConflictError("Cannot record a payment for a cancelled order")
            due = round(order["total_amount"] - PaymentDAO(cur).total_paid(pay.order_id), 2)
            if due <= 0:
                raise ConflictError("This order is already fully paid")
            if pay.amount > due + 0.001:
                raise ValidationError(f"Amount exceeds balance due (₹{due:,.2f})")
            return PaymentDAO(cur).insert(pay)

    def delete(self, payment_id):
        with db.transaction() as cur:
            if not PaymentDAO(cur).delete(payment_id):
                raise NotFoundError("Payment not found")


class ReportService:
    def top_products(self, limit=10):
        with db.transaction() as cur:
            return ReportDAO(cur).top_products(limit)

    def supplier_performance(self):
        with db.transaction() as cur:
            rows = ReportDAO(cur).supplier_performance()
        for r in rows:
            closed = (r["completed"] or 0) + (r["cancelled"] or 0)
            r["completion_rate"] = round(100 * (r["completed"] or 0) / closed, 1) if closed else None
            r["fill_rate"] = round(100 * r["units_received"] / r["units_ordered"], 1) if r["units_ordered"] else None
        return rows

    def warehouse_efficiency(self):
        with db.transaction() as cur:
            rows = ReportDAO(cur).warehouse_efficiency()
        for r in rows:
            r["delivery_rate"] = round(100 * r["orders_delivered"] / r["orders_handled"], 1) if r["orders_handled"] else None
            moved = r["units_shipped"] + r["stock_on_hand"]
            r["turnover_pct"] = round(100 * r["units_shipped"] / moved, 1) if moved else None
        return rows

    def stock_summary(self, threshold=DEFAULT_LOW_STOCK):
        with db.transaction() as cur:
            rows = ReportDAO(cur).stock_summary()
        for r in rows:
            r["level"] = "OUT" if r["total_stock"] == 0 else ("LOW" if r["total_stock"] < threshold else "OK")
        return rows

    def sales_trend(self, days=30):
        start = (datetime.now() - timedelta(days=days - 1)).date()
        buckets = OrderedDict(((start + timedelta(d)).isoformat(), {"units": 0, "revenue": 0.0, "orders": 0})
                              for d in range(days))
        with db.transaction() as cur:
            for r in ReportDAO(cur).orders_since(start.isoformat()):
                key = str(r["order_date"])[:10]
                if key in buckets:
                    b = buckets[key]
                    b["units"] += r["quantity"]
                    b["revenue"] += r["amount"]
                    b["orders"] += 1
        return [{"date": k, **{**v, "revenue": round(v["revenue"], 2)}} for k, v in buckets.items()]

    def dashboard(self, threshold=DEFAULT_LOW_STOCK):
        with db.transaction() as cur:
            rep = ReportDAO(cur)
            kpis = {
                "products": ProductDAO(cur).count(),
                "warehouses": WarehouseDAO(cur).count(),
                "suppliers": SupplierDAO(cur).count(),
                "customers": CustomerDAO(cur).count(),
                **rep.kpis(threshold),
            }
            order_status = rep.status_counts("customer_orders")
            po_status = rep.status_counts("purchase_orders")
            low = InventoryDAO(cur).find_low_stock(threshold)[:8]
            recent = CustomerOrderDAO(cur).find_all_joined()[:8]
            methods = rep.payment_methods()
        return {"kpis": kpis, "order_status": order_status, "po_status": po_status, "low_stock": low,
                "recent_orders": recent, "payment_methods": methods,
                "top_products": self.top_products(5), "warehouses": self.warehouse_efficiency(),
                "sales_trend": self.sales_trend(30), "threshold": threshold}


class AIService:
    """Exposes the AI engine to the API."""

    @staticmethod
    def _run(fn):
        with db.transaction() as cur:
            return fn(AIEngine(cur))

    def summary(self):
        return self._run(lambda ai: ai.summary())

    def forecasts(self):
        return self._run(lambda ai: ai.product_forecasts())

    def forecast_detail(self, product_id, horizon=30):
        def go(ai):
            if product_id not in ai.products:
                raise NotFoundError("Product not found")
            return ai.product_detail(product_id, horizon)
        return self._run(go)

    def stockout_risk(self):
        return self._run(lambda ai: ai.stockout_risk())

    def reorder_suggestions(self):
        return self._run(lambda ai: ai.reorder_suggestions())

    def reorder_for(self, product_id, warehouse_id):
        def go(ai):
            if product_id not in ai.products or warehouse_id not in ai.warehouses:
                raise NotFoundError("Product or warehouse not found")
            return ai.reorder_for(product_id, warehouse_id)
        return self._run(go)

    def supplier_scores(self):
        rows = self._run(lambda ai: list(ai.supplier_scores().values()))
        return sorted([{k: v for k, v in r.items() if not k.startswith("_")} for r in rows], key=lambda r: -r["score"])

    def anomalies(self):
        return self._run(lambda ai: ai.recent_anomalies())

    def apply_reorders(self, items):
        """Create purchase orders from AI suggestions: [{product_id, warehouse_id, supplier_id, quantity}]."""
        if not isinstance(items, list) or not items:
            raise ValidationError("No suggestions selected")
        created = []
        with db.transaction() as cur:
            for it in items:
                po = PurchaseOrder.from_dict(it)
                po.order_date, po.status = now(), "PENDING"
                created.append(PurchaseOrderDAO(cur).insert(po))
        return {"message": f"Created {len(created)} purchase order(s) from AI suggestions", "orders": created}

    def get_settings(self):
        return load_settings()

    def update_settings(self, data):
        return save_settings(data or {})
