"""
Double-submit checks: the same action sent several times at once (a double-click, two staff
members, a retry). The business rule must still hold exactly once.
"""
import threading

import pytest

from conftest import app, scalar, stock


def race(n, send):
    barrier, codes = threading.Barrier(n), []

    def run():
        cl = app.test_client()
        barrier.wait()
        codes.append(send(cl).status_code)

    threads = [threading.Thread(target=run) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return {c: codes.count(c) for c in sorted(set(codes))}


@pytest.mark.tc("TC4.5", "Receive the same PO twice at once", "Stock rises by the PO quantity exactly once")
def test_double_receive(client, make, actual):
    s, w, p = make.supplier(), make.warehouse(), make.product()
    make.set_stock(p["product_id"], w["warehouse_id"], 0)
    po = client.post("/api/purchase-orders", json={"supplier_id": s["supplier_id"], "warehouse_id": w["warehouse_id"],
                                                   "product_id": p["product_id"], "quantity": 50}).get_json()
    codes = race(6, lambda cl: cl.put(f"/api/purchase-orders/{po['order_id']}/status", json={"status": "COMPLETED"}))
    added = stock(p["product_id"], w["warehouse_id"])
    actual(f"6 simultaneous 'Receive' -> {codes}, stock added {added}")
    assert added == 50


@pytest.mark.tc("TC5.9", "Cancel the same order twice at once", "Stock is returned exactly once")
def test_double_cancel(client, make, actual):
    p, w, c = make.product(), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    oid = make.order(c["customer_id"], p["product_id"], 4).get_json()["orders"][0]["order_id"]
    codes = race(6, lambda cl: cl.post(f"/api/orders/{oid}/cancel"))
    left = stock(p["product_id"], w["warehouse_id"])
    actual(f"6 simultaneous 'Cancel' -> {codes}, stock {left} (should be back to 10)")
    assert left == 10


@pytest.mark.tc("TC9.2", "Pay the full balance twice at once", "Total paid never exceeds the order total")
def test_double_payment(client, make, actual):
    p, w, c = make.product(price=100), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 5)
    oid = make.order(c["customer_id"], p["product_id"], 1).get_json()["orders"][0]["order_id"]
    codes = race(6, lambda cl: cl.post("/api/payments", json={"order_id": oid, "amount": 100, "method": "UPI"}))
    paid = float(scalar("SELECT COALESCE(SUM(amount),0) FROM payments WHERE order_id = ?", (oid,)))
    actual(f"6 simultaneous payments of 100 on a 100 order -> {codes}, total paid {paid}")
    assert paid == 100
