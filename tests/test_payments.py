"""Payments (records only, no gateway)."""
import pytest

from conftest import scalar


def paid(oid):
    return float(scalar("SELECT COALESCE(SUM(amount),0) FROM payments WHERE order_id = ?", (oid,)))


@pytest.mark.tc("TC9.1", "Record payments", "Partial payments tracked; overpayment 400; cancelled order 409")
def test_payments(client, make, actual):
    p, w, c = make.product(price=100), make.warehouse(), make.customer()
    make.set_stock(p["product_id"], w["warehouse_id"], 10)
    oid = make.order(c["customer_id"], p["product_id"], 3).get_json()["orders"][0]["order_id"]   # total 300

    assert client.post("/api/payments", json={"order_id": oid, "amount": 100, "method": "UPI"}).status_code == 201
    assert client.post("/api/payments", json={"order_id": oid, "amount": 150, "method": "Cash"}).status_code == 201
    assert paid(oid) == 250
    assert client.get(f"/api/orders/{oid}").get_json()["amount_paid"] == 250

    over = client.post("/api/payments", json={"order_id": oid, "amount": 51, "method": "UPI"})
    assert over.status_code == 400 and paid(oid) == 250
    bad_method = client.post("/api/payments", json={"order_id": oid, "amount": 10, "method": "Bitcoin"})
    zero = client.post("/api/payments", json={"order_id": oid, "amount": 0, "method": "UPI"})
    assert bad_method.status_code == 400 and zero.status_code == 400
    assert client.post("/api/payments", json={"order_id": oid, "amount": 50, "method": "UPI"}).status_code == 201
    full = client.post("/api/payments", json={"order_id": oid, "amount": 1, "method": "UPI"})
    assert full.status_code == 409 and paid(oid) == 300

    oid2 = make.order(c["customer_id"], p["product_id"], 1).get_json()["orders"][0]["order_id"]
    client.post(f"/api/orders/{oid2}/cancel")
    cancelled = client.post("/api/payments", json={"order_id": oid2, "amount": 10, "method": "UPI"})
    assert cancelled.status_code == 409 and paid(oid2) == 0
    actual(f"100 + 150 = 250 of 300 tracked; 51 more -> 400 '{over.get_json()['error']}'; bad method/zero -> 400; "
           f"paid to 300 then extra -> 409; cancelled order -> 409")
