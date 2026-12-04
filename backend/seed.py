"""
Sample data for all 8 tables so the website is usable immediately.
    python seed.py           -> seed only if the database is empty
    python seed.py --reset   -> wipe all tables and reseed
"""
import random
import sys
from datetime import datetime, timedelta

from database import db
from dao import (ProductDAO, WarehouseDAO, SupplierDAO, CustomerDAO, InventoryDAO,
                 PurchaseOrderDAO, CustomerOrderDAO, PaymentDAO)
from models import Product, Warehouse, Supplier, Customer, PurchaseOrder, CustomerOrder, Payment

PRODUCTS = [
    ("Wireless Optical Mouse", "ELE-MOU-001", 699), ("Mechanical Keyboard", "ELE-KEY-002", 2499),
    ("27\" LED Monitor", "ELE-MON-003", 13999), ("USB-C Charger 65W", "ELE-CHG-004", 1599),
    ("Bluetooth Earbuds", "ELE-EAR-005", 1999), ("Power Bank 20000mAh", "ELE-PWB-006", 1799),
    ("HDMI Cable 2m", "ELE-HDM-007", 349), ("External SSD 1TB", "ELE-SSD-008", 6999),
    ("Office Chair Ergonomic", "FUR-CHR-009", 8499), ("Steel Storage Rack", "FUR-RCK-010", 5499),
    ("A4 Copier Paper (500)", "STA-PAP-011", 299), ("Gel Pen Pack (10)", "STA-PEN-012", 120),
    ("Cardboard Box Large", "PKG-BOX-013", 45), ("Bubble Wrap Roll 50m", "PKG-BUB-014", 650),
    ("Packing Tape (6 pcs)", "PKG-TAP-015", 240), ("Basmati Rice 5kg", "FMC-RIC-016", 549),
    ("Sunflower Oil 1L", "FMC-OIL-017", 165), ("Green Tea (100 bags)", "FMC-TEA-018", 399),
    ("Hand Sanitizer 500ml", "FMC-SAN-019", 199), ("LED Bulb 9W", "ELE-BLB-020", 99),
]
WAREHOUSES = [
    ("Central Hub", "Vijayawada"), ("Deccan Fulfilment", "Hyderabad"), ("Coastal Depot", "Chennai"),
    ("Silicon Storage", "Bengaluru"), ("Port Warehouse", "Visakhapatnam"), ("Western Gateway", "Mumbai"),
]
SUPPLIERS = [
    ("TechSource Distributors", "+91 98480 11223 · sales@techsource.in"),
    ("Andhra Packaging Co.", "+91 94400 55678 · orders@appack.in"),
    ("Prime Office Supplies", "+91 90000 33445 · contact@primeoffice.in"),
    ("Godavari Agro Foods", "+91 98661 77889 · supply@godavariagro.in"),
    ("Metro Furniture Works", "+91 99890 22334 · b2b@metrofurniture.in"),
    ("BrightHome Electricals", "+91 97010 66770 · trade@brighthome.in"),
]
CUSTOMERS = [
    ("Ravi Kumar", "+91 98490 12345 · ravi.k@gmail.com"), ("Priya Sharma", "+91 99080 23456 · priya.s@outlook.com"),
    ("Anil Reddy", "+91 94410 34567 · anilreddy@yahoo.in"), ("Sneha Patel", "+91 98200 45678 · sneha.p@gmail.com"),
    ("Kiran Rao", "+91 90300 56789 · kiranrao@gmail.com"), ("Lakshmi Devi", "+91 96760 67890 · lakshmi.d@gmail.com"),
    ("Mohammed Irfan", "+91 98850 78901 · irfan.m@gmail.com"), ("Deepika Nair", "+91 94470 89012 · deepika.n@gmail.com"),
    ("Suresh Babu", "+91 93910 90123 · sureshbabu@gmail.com"), ("Kavya Iyer", "+91 98410 01234 · kavya.iyer@gmail.com"),
    ("Vikram Singh", "+91 98110 11235 · vikram.s@gmail.com"), ("Harika Chowdary", "+91 77020 22346 · harika.c@gmail.com"),
]
SUPPLIER_FOR = {"ELE": [0, 5], "FUR": [4], "STA": [2], "PKG": [1], "FMC": [3]}


def ts(days_ago, rnd):
    t = datetime.now() - timedelta(days=days_ago, hours=rnd.randint(0, 9), minutes=rnd.randint(0, 59))
    return t.strftime("%Y-%m-%d %H:%M:%S")


TABLES = ("payments", "customer_orders", "purchase_orders", "inventory",
          "customers", "suppliers", "warehouses", "products")


def clear(cur):
    """Empty every table and restart IDs at 1."""
    if db.is_pg:
        cur.execute(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE")
        return
    for t in TABLES:
        cur.execute(f"DELETE FROM {t}")
    cur.execute("DELETE FROM sqlite_sequence")


# Demand profile per product: (orders per day across all warehouses, trend over the period)
# trend +0.8 = demand grows ~80% over 120 days, -0.5 = falls ~50%
DEMAND = [(0.55, 0.3), (0.30, 0.6), (0.08, 0.2), (0.35, 0.4), (0.45, 1.0), (0.30, 0.2), (0.40, -0.5),
          (0.12, 0.5), (0.06, 0.0), (0.04, -0.2), (0.45, 0.1), (0.35, 0.0), (0.60, 0.4), (0.20, 0.0),
          (0.35, 0.2), (0.40, 0.3), (0.35, 0.1), (0.18, 0.8), (0.25, -0.4), (0.50, 0.2)]
WEEKDAY = [1.15, 1.1, 1.05, 1.1, 1.2, 0.8, 0.5]          # Mon..Sun
SUPPLIER_RELIABILITY = [0.95, 0.85, 0.97, 0.90, 0.60, 0.80]
DAYS = 120


def _poisson(rnd, lam):
    l, k, p = pow(2.718281828, -lam), 0, 1.0
    while True:
        p *= rnd.random()
        if p <= l:
            return k
        k += 1


def _qty(rnd, price):
    return rnd.randint(1, 10) if price < 1000 else rnd.randint(1, 3)


def seed(cur):
    rnd = random.Random(42)
    p_dao, inv = ProductDAO(cur), InventoryDAO(cur)
    prods = [p_dao.insert(Product(n, s, float(pr))) for n, s, pr in PRODUCTS]
    whs = [WarehouseDAO(cur).insert(Warehouse(n, c)) for n, c in WAREHOUSES]
    sups = [SupplierDAO(cur).insert(Supplier(n, c)) for n, c in SUPPLIERS]
    custs = [CustomerDAO(cur).insert(Customer(n, c)) for n, c in CUSTOMERS]

    # Which warehouses stock each product, and how much of its demand each one serves
    stocked = {}
    for p in prods:
        chosen = rnd.sample(whs, rnd.randint(3, 5))
        weights = [rnd.uniform(0.5, 3.0) for _ in chosen]
        stocked[p["product_id"]] = list(zip(chosen, weights))

    # Customer orders: 120 days with growth/decline trends and a weekly pattern
    o_dao, pay_dao = CustomerOrderDAO(cur), PaymentDAO(cur)
    methods = ["UPI", "UPI", "UPI", "Credit Card", "Debit Card", "Net Banking", "Cash"]
    today = datetime.now()
    for age in range(DAYS - 1, -1, -1):
        day = today - timedelta(days=age)
        t = (DAYS - 1 - age) / (DAYS - 1)
        for i, p in enumerate(prods):
            base, trend = DEMAND[i]
            lam = base * (1 + trend * (t - 0.5)) * WEEKDAY[day.weekday()]
            for _ in range(_poisson(rnd, max(lam, 0.01))):
                wh = rnd.choices([w for w, _ in stocked[p["product_id"]]], [x for _, x in stocked[p["product_id"]]])[0]
                if age > 10:
                    status = rnd.choices(["DELIVERED", "CANCELLED"], [14, 1])[0]
                elif age > 3:
                    status = rnd.choice(["SHIPPED", "DELIVERED", "SHIPPED"])
                else:
                    status = rnd.choice(["PLACED", "PLACED", "SHIPPED"])
                qty = _qty(rnd, p["price"])
                when = (day.replace(hour=rnd.randint(9, 19), minute=rnd.randint(0, 59), second=0)).strftime("%Y-%m-%d %H:%M:%S")
                row = o_dao.insert(CustomerOrder(rnd.choice(custs)["customer_id"], p["product_id"],
                                                 wh["warehouse_id"], qty, when, status))
                if status in ("DELIVERED", "SHIPPED") or (status == "PLACED" and rnd.random() < 0.5):
                    total = round(qty * p["price"], 2)
                    amount = total if rnd.random() < 0.9 else round(total / 2, 2)
                    pay_dao.insert(Payment(row["order_id"], amount, rnd.choice(methods), when))

    # A few unusually large orders in the last 3 weeks (for anomaly detection to find)
    for idx, mult in ((0, 9), (12, 8), (15, 7)):
        p = prods[idx]
        wh = stocked[p["product_id"]][0][0]
        o_dao.insert(CustomerOrder(rnd.choice(custs)["customer_id"], p["product_id"], wh["warehouse_id"],
                                   (10 if p["price"] < 1000 else 3) * mult, ts(rnd.randint(2, 20), rnd), "DELIVERED"))

    # Current stock: between ~3 and ~80 days of expected demand, so risk levels vary
    for i, p in enumerate(prods):
        base, trend = DEMAND[i]
        avg_q = 5.5 if p["price"] < 1000 else 2
        wsum = sum(x for _, x in stocked[p["product_id"]])
        for w, x in stocked[p["product_id"]]:
            rate = base * (1 + trend * 0.5) * avg_q * x / wsum
            if rnd.random() < 0.22:                      # a few genuinely at risk
                qty = int(rate * rnd.choice([3, 5, 8, 12]) + rnd.randint(0, 3))
            else:                                         # most are healthy
                qty = int(rate * rnd.choice([45, 60, 90, 120, 150]) + rnd.randint(25, 60))
            inv.set_quantity(p["product_id"], w["warehouse_id"], max(0, qty))

    # Purchase orders: suppliers differ in reliability (drives the AI supplier score)
    po_dao = PurchaseOrderDAO(cur)
    cat_suppliers = {}
    for cat, idxs in SUPPLIER_FOR.items():
        cat_suppliers[cat] = idxs
    for _ in range(75):
        p = rnd.choice(prods)
        s_idx = rnd.choice(cat_suppliers[p["sku"][:3]])
        age = rnd.randint(0, DAYS)
        if age < 6:
            status = "PENDING"
        else:
            status = "COMPLETED" if rnd.random() < SUPPLIER_RELIABILITY[s_idx] else "CANCELLED"
        wh = rnd.choice(stocked[p["product_id"]])[0]
        po_dao.insert(PurchaseOrder(sups[s_idx]["supplier_id"], wh["warehouse_id"], p["product_id"],
                                    rnd.choice([50, 100, 150, 200]), ts(age, rnd), status))


def seed_if_empty():
    with db.transaction() as cur:
        if ProductDAO(cur).count() == 0 and WarehouseDAO(cur).count() == 0:
            seed(cur)
            print(" * Sample data loaded")


if __name__ == "__main__":
    db.init_schema()
    if "--reset" in sys.argv:
        with db.transaction() as cur:
            clear(cur)
            seed(cur)
        print("Database reset and reseeded.")
    else:
        seed_if_empty()
