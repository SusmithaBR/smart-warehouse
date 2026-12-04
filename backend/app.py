"""
APPLICATION TIER — Flask REST API (controller layer).

Run:  python app.py      ->  http://localhost:5000
The same server also serves the frontend from ../frontend so the whole
3-tier system starts with one command. The frontend can also be hosted
separately (see README) and pointed at this API.
"""
import os

from flask import Flask, jsonify, request, send_from_directory

from database import db, IntegrityViolation
from models import ValidationError, NotFoundError, ConflictError, ORDER_STATUSES, PO_STATUSES, PAYMENT_METHODS
from services import (ProductService, WarehouseService, SupplierService, CustomerService, InventoryService,
                      PurchaseOrderService, OrderService, PaymentService, ReportService, AIService,
                      DEFAULT_LOW_STOCK)

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

app = Flask(__name__, static_folder=None)
app.json.sort_keys = False

products, warehouses = ProductService(), WarehouseService()
suppliers, customers = SupplierService(), CustomerService()
inventory, purchase_orders = InventoryService(), PurchaseOrderService()
orders, payments, reports = OrderService(), PaymentService(), ReportService()
ai = AIService()


def body():
    return request.get_json(silent=True) or {}


def threshold():
    try:
        return max(1, int(request.args.get("threshold", DEFAULT_LOW_STOCK)))
    except ValueError:
        return DEFAULT_LOW_STOCK


@app.after_request
def cors(resp):
    # Allows the frontend to be served from a different origin (e.g. Live Server on :5500)
    resp.headers["Access-Control-Allow-Origin"] = os.getenv("CORS_ORIGIN", "*")
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    return resp


@app.errorhandler(ValidationError)
@app.errorhandler(NotFoundError)
@app.errorhandler(ConflictError)
def handle_service_error(e):
    return jsonify(error=str(e)), e.status


@app.errorhandler(IntegrityViolation)
def handle_integrity(e):
    return jsonify(error=f"Database constraint violated: {e}"), 409


@app.route("/api/<path:_any>", methods=["OPTIONS"])
def preflight(_any):
    return "", 204


# ------------------------------------------------------------ meta
@app.get("/api/health")
def health():
    return jsonify(status="ok", database=db.engine)


@app.get("/api/meta")
def meta():
    return jsonify(order_statuses=ORDER_STATUSES, po_statuses=PO_STATUSES,
                   payment_methods=PAYMENT_METHODS, low_stock_threshold=DEFAULT_LOW_STOCK, database=db.engine)


# ------------------------------------------------------------ simple CRUD resources
def register_crud(name, service):
    def list_all():
        return jsonify(service.list())

    def create():
        return jsonify(service.create(body())), 201

    def get_one(entity_id):
        return jsonify(service.get(entity_id))

    def update(entity_id):
        return jsonify(service.update(entity_id, body()))

    def delete(entity_id):
        service.delete(entity_id)
        return jsonify(message="Deleted")

    app.add_url_rule(f"/api/{name}", f"{name}_list", list_all, methods=["GET"])
    app.add_url_rule(f"/api/{name}", f"{name}_create", create, methods=["POST"])
    app.add_url_rule(f"/api/{name}/<int:entity_id>", f"{name}_get", get_one, methods=["GET"])
    app.add_url_rule(f"/api/{name}/<int:entity_id>", f"{name}_update", update, methods=["PUT"])
    app.add_url_rule(f"/api/{name}/<int:entity_id>", f"{name}_delete", delete, methods=["DELETE"])


register_crud("products", products)
register_crud("warehouses", warehouses)
register_crud("suppliers", suppliers)
register_crud("customers", customers)


# ------------------------------------------------------------ inventory
@app.get("/api/inventory")
def inventory_list():
    return jsonify(inventory.list(request.args.get("warehouse_id", type=int),
                                  request.args.get("product_id", type=int)))


@app.post("/api/inventory")
def inventory_set():
    return jsonify(inventory.set_stock(body())), 201


@app.put("/api/inventory/<int:inventory_id>")
def inventory_update(inventory_id):
    return jsonify(inventory.update_quantity(inventory_id, body()))


@app.delete("/api/inventory/<int:inventory_id>")
def inventory_delete(inventory_id):
    inventory.delete(inventory_id)
    return jsonify(message="Deleted")


@app.post("/api/inventory/transfer")
def inventory_transfer():
    return jsonify(inventory.transfer(body()))


@app.get("/api/inventory/low-stock")
def inventory_low():
    return jsonify(inventory.low_stock(threshold()))


# ------------------------------------------------------------ purchase orders
@app.get("/api/purchase-orders")
def po_list():
    return jsonify(purchase_orders.list(request.args.get("status")))


@app.post("/api/purchase-orders")
def po_create():
    return jsonify(purchase_orders.create(body())), 201


@app.put("/api/purchase-orders/<int:order_id>")
def po_update(order_id):
    return jsonify(purchase_orders.update(order_id, body()))


@app.put("/api/purchase-orders/<int:order_id>/status")
def po_status(order_id):
    return jsonify(purchase_orders.set_status(order_id, body().get("status")))


@app.delete("/api/purchase-orders/<int:order_id>")
def po_delete(order_id):
    purchase_orders.delete(order_id)
    return jsonify(message="Deleted")


# ------------------------------------------------------------ customer orders
@app.get("/api/orders")
def order_list():
    return jsonify(orders.list(request.args.get("status"), request.args.get("customer_id", type=int)))


@app.post("/api/orders")
def order_place():
    return jsonify(orders.place_order(body())), 201


@app.post("/api/orders/preview")
def order_preview():
    return jsonify(orders.preview(body()))


@app.get("/api/orders/<int:order_id>")
def order_track(order_id):
    return jsonify(orders.get(order_id))


@app.put("/api/orders/<int:order_id>/status")
def order_status(order_id):
    return jsonify(orders.update_status(order_id, body().get("status")))


@app.post("/api/orders/<int:order_id>/cancel")
def order_cancel(order_id):
    return jsonify(orders.cancel(order_id))


# ------------------------------------------------------------ payments
@app.get("/api/payments")
def payment_list():
    return jsonify(payments.list())


@app.post("/api/payments")
def payment_create():
    return jsonify(payments.create(body())), 201


@app.delete("/api/payments/<int:payment_id>")
def payment_delete(payment_id):
    payments.delete(payment_id)
    return jsonify(message="Deleted")


# ------------------------------------------------------------ reports
@app.get("/api/reports/dashboard")
def rep_dashboard():
    return jsonify(reports.dashboard(threshold()))


@app.get("/api/reports/top-products")
def rep_top():
    return jsonify(reports.top_products(request.args.get("limit", 10, type=int)))


@app.get("/api/reports/supplier-performance")
def rep_suppliers():
    return jsonify(reports.supplier_performance())


@app.get("/api/reports/warehouse-efficiency")
def rep_warehouses():
    return jsonify(reports.warehouse_efficiency())


@app.get("/api/reports/stock-summary")
def rep_stock():
    return jsonify(reports.stock_summary(threshold()))


@app.get("/api/reports/sales-trend")
def rep_trend():
    return jsonify(reports.sales_trend(min(max(request.args.get("days", 30, type=int), 7), 180)))


# ------------------------------------------------------------ AI features
@app.get("/api/ai/summary")
def ai_summary():
    return jsonify(ai.summary())


@app.get("/api/ai/forecast")
def ai_forecasts():
    return jsonify(ai.forecasts())


@app.get("/api/ai/forecast/<int:product_id>")
def ai_forecast_detail(product_id):
    return jsonify(ai.forecast_detail(product_id, min(max(request.args.get("horizon", 30, type=int), 7), 90)))


@app.get("/api/ai/stockout-risk")
def ai_risk():
    return jsonify(ai.stockout_risk())


@app.get("/api/ai/reorder-suggestions")
def ai_reorder():
    pid, wid = request.args.get("product_id", type=int), request.args.get("warehouse_id", type=int)
    if pid and wid:
        return jsonify(ai.reorder_for(pid, wid))
    return jsonify(ai.reorder_suggestions())


@app.post("/api/ai/reorder-suggestions/apply")
def ai_reorder_apply():
    return jsonify(ai.apply_reorders(body().get("items"))), 201


@app.get("/api/ai/supplier-scores")
def ai_suppliers():
    return jsonify(ai.supplier_scores())


@app.get("/api/ai/anomalies")
def ai_anomalies():
    return jsonify(ai.anomalies())


@app.get("/api/ai/settings")
def ai_get_settings():
    return jsonify(ai.get_settings())


@app.put("/api/ai/settings")
def ai_put_settings():
    return jsonify(ai.update_settings(body()))


# ------------------------------------------------------------ presentation tier (static frontend)
@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/<path:filename>")
def static_files(filename):
    return send_from_directory(FRONTEND_DIR, filename)


def bootstrap():
    db.init_schema()
    if os.getenv("SEED_ON_EMPTY", "true").lower() == "true":
        from seed import seed_if_empty
        seed_if_empty()


bootstrap()

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f" * Smart Warehouse API using {db.engine} — open http://localhost:{port}")
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_DEBUG") == "1")
