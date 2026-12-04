"""
Frontend check with Playwright (headless Chromium).
Starts the real server on a temporary database, opens every page, then does one full
flow through the UI: place order -> stock drops in Inventory -> ship -> deliver -> pay.
Screenshots go to tests/screenshots/.
"""
import json
import os
import re
import tempfile
import urllib.request

import pytest

from conftest import uid
from test_fr7_database import _free_port, _start_server

sync_api = pytest.importorskip("playwright.sync_api")
SHOTS = os.path.join(os.path.dirname(__file__), "screenshots")

PAGES = [("dashboard", "Dashboard"), ("products", "Products"), ("warehouses", "Warehouses"),
         ("inventory", "Inventory"), ("suppliers", "Suppliers"), ("purchase-orders", "Purchase Orders"),
         ("customers", "Customers"), ("orders", "Customer Orders"), ("payments", "Payments"),
         ("ai", "AI Insights"), ("reports", "Reports & Analytics")]


@pytest.fixture(scope="module")
def server():
    env = dict(os.environ)
    env["SQLITE_PATH"] = os.path.join(tempfile.mkdtemp(prefix="sw-ui-"), "ui.db")
    env["AI_SETTINGS_PATH"] = os.path.join(os.path.dirname(env["SQLITE_PATH"]), "ai.json")
    env["SEED_ON_EMPTY"] = "true"
    port = _free_port()
    proc = _start_server(env, port)
    yield f"http://127.0.0.1:{port}"
    proc.terminate()
    proc.wait(10)


@pytest.fixture(scope="module")
def browser():
    os.makedirs(SHOTS, exist_ok=True)
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    pg = browser.new_page(viewport={"width": 1440, "height": 900})
    pg.errors = []
    pg.on("console", lambda m: m.type == "error" and pg.errors.append(m.text))
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    yield pg
    pg.close()


@pytest.mark.tc("TC11.0", "Frontend uses the server that serves it",
                "With the backend on a port other than 5000, all /api calls go to that same server")
def test_api_base_same_origin(server, browser, actual):
    pg = browser.new_page()
    urls = []
    pg.on("request", lambda r: "/api/" in r.url and urls.append(r.url))
    pg.goto(f"{server}/#/dashboard")
    pg.wait_for_timeout(2500)
    pg.close()
    elsewhere = sorted({u.split("/api/")[0] for u in urls if not u.startswith(server)})
    actual(f"page served from {server}; {len(urls)} API calls, sent to other servers: {elsewhere or 'none'}")
    assert urls and not elsewhere


def api(base, path, data=None, method=None):
    req = urllib.request.Request(f"{base}/api{path}", method=method or ("POST" if data is not None else "GET"),
                                 headers={"Content-Type": "application/json"},
                                 data=json.dumps(data).encode() if data is not None else None)
    return json.load(urllib.request.urlopen(req))


def wait_loaded(page):
    page.wait_for_function("() => !document.querySelector('#view .loading')", timeout=15000)
    page.wait_for_load_state("networkidle")


@pytest.mark.parametrize("route,title", [
    pytest.param(r, t, marks=pytest.mark.tc(f"TC11.{i}", f"UI page #/{r}", "Page renders with data, no JS errors"))
    for i, (r, t) in enumerate(PAGES, 1)])
def test_page_loads(server, page, route, title, actual):
    page.goto(f"{server}/#/{route}")
    wait_loaded(page)
    assert page.locator("#pageTitle").inner_text() == title
    view = page.locator("#view").inner_text()
    assert "Could not load this page" not in view
    rows = page.locator("#view table tbody tr").count()
    cards = page.locator("#view .kpi, #view .panel").count()
    assert len(view) > 100 and (rows > 0 or cards > 0)
    page.screenshot(path=os.path.join(SHOTS, f"page-{route}.png"), full_page=True)
    actual(f"title '{title}', {rows} table rows, {cards} panels, JS errors: {len(page.errors)}")
    assert page.errors == [], page.errors


@pytest.mark.tc("TC11.12", "Full UI flow", "Place order -> stock drops in Inventory -> ship -> deliver -> pay, all saved")
def test_ui_flow(server, page, actual):
    name = f"UI Flow Widget {uid()}"
    prod = api(server, "/products", {"name": name, "sku": f"UI-{uid()}", "price": 200})
    wh = api(server, "/warehouses")[0]
    api(server, "/inventory", {"product_id": prod["product_id"], "warehouse_id": wh["warehouse_id"], "quantity": 25})
    cust = api(server, "/customers")[0]

    # 1. place the order through the form
    page.goto(f"{server}/#/orders?new=1")
    wait_loaded(page)
    form = page.locator("#modal form")
    form.locator("select[name=customer_id]").select_option(str(cust["customer_id"]))
    form.locator("select[name=product_id]").select_option(str(prod["product_id"]))
    form.locator("input[name=quantity]").fill("3")
    page.locator("#modal .ai-box").first.wait_for(timeout=10000)
    page.screenshot(path=os.path.join(SHOTS, "flow-1-place-order-preview.png"))
    form.locator("button[type=submit]").click()
    page.locator(".toast", has_text="Order confirmed").wait_for(timeout=10000)
    page.screenshot(path=os.path.join(SHOTS, "flow-2-order-confirmed.png"))
    order = next(o for o in api(server, "/orders") if o["product_id"] == prod["product_id"])
    oid = order["order_id"]
    assert order["status"] == "PLACED" and order["quantity"] == 3

    # 2. stock dropped from 25 to 22 on the Inventory page
    page.goto(f"{server}/#/inventory")
    wait_loaded(page)
    page.locator("#view [data-search]").fill(name)
    row = page.locator("#view table tbody tr", has_text=name)
    row.first.wait_for()
    assert re.search(r"\b22\b", row.first.inner_text()), row.first.inner_text()
    page.screenshot(path=os.path.join(SHOTS, "flow-3-inventory-after-order.png"))

    # 3. ship, deliver, pay from the Orders page
    page.goto(f"{server}/#/orders")
    wait_loaded(page)

    def click(act):
        page.locator("#view [data-search]").fill(name)
        page.locator(f"#view [data-act={act}][data-id='{oid}']").click()

    click("ship")
    page.locator(".toast", has_text=f"Order #{oid} shipped").wait_for()
    click("deliver")
    page.locator(".toast", has_text=f"Order #{oid} delivered").wait_for()
    page.wait_for_load_state("networkidle")
    click("pay")
    pay_form = page.locator("#modal form")
    assert pay_form.locator("input[name=amount]").input_value() in ("600", "600.00")
    pay_form.locator("select[name=method]").select_option("UPI")
    page.screenshot(path=os.path.join(SHOTS, "flow-4-payment-form.png"))
    pay_form.locator("button[type=submit]").click()
    page.locator(".toast", has_text="Payment recorded").wait_for()
    page.wait_for_load_state("networkidle")
    page.locator("#view [data-search]").fill(name)
    page.locator("#view table tbody tr", has_text=name).locator(".badge, span", has_text=re.compile(r"^PAID$")).first.wait_for(timeout=10000)
    page.screenshot(path=os.path.join(SHOTS, "flow-5-delivered-and-paid.png"))

    final = api(server, f"/orders/{oid}")
    inv = api(server, f"/inventory?product_id={prod['product_id']}")[0]["quantity"]
    assert final["status"] == "DELIVERED" and final["amount_paid"] == 600 and inv == 22
    actual(f"order #{oid} placed in UI (AI preview shown), Inventory page shows 22 of 25, shipped, delivered, "
           f"paid 600 by UPI; DB agrees; JS errors: {len(page.errors)}")
    assert page.errors == [], page.errors
