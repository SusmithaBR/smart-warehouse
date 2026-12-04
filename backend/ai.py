"""
AI ENGINE — machine-learning features built on the order history.

  1. Demand forecasting      Ridge regression per product on daily sales
                             (trend + weekly seasonality, recent days weighted more)
  2. Stockout prediction     days of stock left per product per warehouse
  3. Smart reorder           reorder point + safety stock -> suggested PO quantity
                             and the most reliable supplier; optional auto-reorder
  4. Supplier reliability    0-100 score from completion and fill rates
  5. Anomaly detection       robust z-score (median / MAD) on order quantities
  6. AI warehouse selection  ships from the warehouse that keeps the most
                             days of cover after the order

Used by the service layer; works with both PostgreSQL and SQLite.
"""
import json
import math
import os
from datetime import datetime, timedelta

import numpy as np
from sklearn.linear_model import Ridge

from dao import ProductDAO, WarehouseDAO, InventoryDAO, CustomerOrderDAO, PurchaseOrderDAO, SupplierDAO

HISTORY_DAYS = 120
SETTINGS_FILE = os.getenv("AI_SETTINGS_PATH") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_settings.json")
DEFAULT_SETTINGS = {"auto_reorder": True, "lead_time_days": 7, "cover_days": 21, "service_level": 0.95}
Z_SCORES = {0.90: 1.28, 0.95: 1.65, 0.98: 2.05, 0.99: 2.33}


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            s.update({k: v for k, v in json.load(f).items() if k in DEFAULT_SETTINGS})
    except (OSError, ValueError):
        pass
    return s


def save_settings(new):
    s = load_settings()
    if "auto_reorder" in new:
        s["auto_reorder"] = bool(new["auto_reorder"])
    for key, lo, hi in (("lead_time_days", 1, 60), ("cover_days", 7, 120)):
        if key in new:
            s[key] = max(lo, min(hi, int(new[key])))
    if "service_level" in new and float(new["service_level"]) in Z_SCORES:
        s["service_level"] = float(new["service_level"])
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(s, f, indent=2)
    except OSError:          # read-only filesystem: keep settings for this run only
        DEFAULT_SETTINGS.update(s)
    return s


def _round_up(x, step=10):
    return int(math.ceil(max(x, step) / step) * step)


class AIEngine:
    """Build once per request from an open transaction cursor."""

    def __init__(self, cur, today=None):
        self.cur = cur
        self.settings = load_settings()
        self.today = (today or datetime.now()).date()
        self.start = self.today - timedelta(days=HISTORY_DAYS - 1)
        self._load()

    # ------------------------------------------------------------------ data
    def _load(self):
        c = self.cur
        self.products = {p["product_id"]: p for p in ProductDAO(c).find_all()}
        self.warehouses = {w["warehouse_id"]: w for w in WarehouseDAO(c).find_all()}
        self.inventory = InventoryDAO(c).find_all()
        self.orders = CustomerOrderDAO(c).find_active()
        self.pos = PurchaseOrderDAO(c).find_all()
        self.suppliers = {s["supplier_id"]: s for s in SupplierDAO(c).find_all()}

        n = HISTORY_DAYS
        self.daily = {pid: np.zeros(n) for pid in self.products}
        self.wh_units = {}           # (pid, wid) -> units in history window
        self.qty_hist = {}           # pid -> [order quantities]
        self.first_sale = {}
        for o in self.orders:
            d = datetime.strptime(str(o["order_date"])[:10], "%Y-%m-%d").date()
            pid = o["product_id"]
            self.qty_hist.setdefault(pid, []).append(o["quantity"])
            idx = (d - self.start).days
            if 0 <= idx < n and pid in self.daily:
                self.daily[pid][idx] += o["quantity"]
                key = (pid, o["warehouse_id"])
                self.wh_units[key] = self.wh_units.get(key, 0) + o["quantity"]
                self.first_sale[pid] = min(self.first_sale.get(pid, idx), idx)
        self.pending = {}
        for po in self.pos:
            if po["status"] == "PENDING":
                key = (po["product_id"], po["warehouse_id"])
                self.pending[key] = self.pending.get(key, 0) + po["quantity"]
        self._forecasts = {}
        self._scores = None

    # ------------------------------------------------------------ 1. forecast
    def forecast(self, pid, horizon=30):
        """Ridge regression on [trend, weekday sin/cos]; returns dict with daily forecast."""
        key = (pid, horizon)
        if key in self._forecasts:
            return self._forecasts[key]
        y_all = self.daily.get(pid, np.zeros(HISTORY_DAYS))
        start = self.first_sale.get(pid, HISTORY_DAYS - 1)
        start = min(start, HISTORY_DAYS - 14)            # always use at least 14 days
        y = y_all[start:].copy()
        n = len(y)
        # Outlier capping: unusual spikes (e.g. one bulk order) must not distort the forecast
        nz = y[y > 0]
        if len(nz) >= 5:
            cap = max(float(np.percentile(nz, 90)) * 1.5, float(np.median(nz)) * 2)
            y = np.minimum(y, cap)
        sale_days = int((y > 0).sum())

        def feats(t_idx):
            t = np.asarray(t_idx, dtype=float)
            dow = np.array([(self.start + timedelta(days=int(start + i))).weekday() for i in t_idx], dtype=float)
            return np.column_stack([t / max(n, 1), np.sin(2 * np.pi * dow / 7), np.cos(2 * np.pi * dow / 7)])

        if sale_days >= 4:
            X = feats(range(n))
            w = 0.98 ** (n - 1 - np.arange(n))           # recent days count more
            model = Ridge(alpha=1.0).fit(X, y, sample_weight=w)
            pred = np.clip(model.predict(feats(range(n, n + horizon))), 0, None)
            resid = y - model.predict(X)
            sigma = float(np.sqrt(np.average(resid ** 2, weights=w)))
            method = "Ridge regression (trend + weekly pattern)"
            # blend with recent average to keep sparse series stable
            recent = y[-28:].mean() if n >= 28 else y.mean()
            pred = 0.7 * pred + 0.3 * recent
        else:
            rate = y.mean() if n else 0.0
            pred = np.full(horizon, rate)
            sigma = float(y.std()) if n else 0.0
            method = "Average (not enough history)"

        last30 = y[-30:].mean() if n else 0.0
        next30 = pred.mean() if horizon else 0.0
        change = ((next30 - last30) / last30 * 100) if last30 > 0 else 0.0
        trend = "UP" if change > 12 else "DOWN" if change < -12 else "STABLE"
        confidence = "HIGH" if sale_days >= 25 else "MEDIUM" if sale_days >= 10 else "LOW"
        result = {
            "product_id": pid,
            "daily_rate": round(float(pred[:7].mean()) if horizon >= 7 else float(next30), 2),
            "forecast_7": round(float(pred[:7].sum()), 1),
            "forecast_30": round(float(pred[:30].sum()), 1),
            "last_30_actual": int(y[-30:].sum()),
            "trend": trend,
            "trend_pct": round(float(change), 1),
            "confidence": confidence,
            "sigma": sigma,
            "method": method,
            "series": pred,
        }
        self._forecasts[key] = result
        return result

    def warehouse_share(self, pid):
        """Share of a product's demand served by each warehouse (Laplace smoothed)."""
        stocked = [r["warehouse_id"] for r in self.inventory if r["product_id"] == pid]
        whs = set(stocked) | {w for (p, w) in self.wh_units if p == pid}
        if not whs:
            return {}
        counts = {w: self.wh_units.get((pid, w), 0) + 1.0 for w in whs}
        total = sum(counts.values())
        return {w: c / total for w, c in counts.items()}

    def rate_at(self, pid, wid):
        return self.forecast(pid)["daily_rate"] * self.warehouse_share(pid).get(wid, 0.0)

    # ---------------------------------------------------- 2. stockout risk
    @staticmethod
    def risk_level(days_left, qty):
        if qty == 0:
            return "OUT"
        if days_left is None:
            return "NO_DEMAND"
        if days_left <= 7:
            return "CRITICAL"
        if days_left <= 14:
            return "WARNING"
        return "HEALTHY"

    def days_left(self, pid, wid, qty):
        rate = self.rate_at(pid, wid)
        return None if rate < 0.01 else round(qty / rate, 1)

    def stockout_risk(self):
        rows = []
        for r in self.inventory:
            pid, wid, qty = r["product_id"], r["warehouse_id"], r["quantity"]
            p, w = self.products[pid], self.warehouses[wid]
            rate = self.rate_at(pid, wid)
            dl = None if rate < 0.01 else round(qty / rate, 1)
            rows.append({
                "inventory_id": r["inventory_id"], "product_id": pid, "warehouse_id": wid,
                "product_name": p["name"], "sku": p["sku"], "warehouse_name": w["name"], "city": w["city"],
                "quantity": qty, "daily_rate": round(rate, 2), "days_left": dl,
                "stockout_date": (self.today + timedelta(days=int(dl))).isoformat() if dl is not None else None,
                "pending_po": self.pending.get((pid, wid), 0),
                "risk": self.risk_level(dl, qty),
            })
        order = {"OUT": 0, "CRITICAL": 1, "WARNING": 2, "HEALTHY": 3, "NO_DEMAND": 4}
        return sorted(rows, key=lambda x: (order[x["risk"]], x["days_left"] if x["days_left"] is not None else 1e9))

    # ----------------------------------------------- 4. supplier reliability
    def supplier_scores(self):
        if self._scores is not None:
            return self._scores
        stats = {sid: {"completed": 0, "cancelled": 0, "pending": 0, "ordered": 0, "received": 0, "products": set()}
                 for sid in self.suppliers}
        for po in self.pos:
            s = stats.get(po["supplier_id"])
            if s is None:
                continue
            s["products"].add(po["product_id"])
            if po["status"] == "COMPLETED":
                s["completed"] += 1
                s["received"] += po["quantity"]
                s["ordered"] += po["quantity"]
            elif po["status"] == "CANCELLED":
                s["cancelled"] += 1
                s["ordered"] += po["quantity"]
            else:
                s["pending"] += 1
        max_vol = max([s["completed"] for s in stats.values()] + [1])
        out = {}
        for sid, s in stats.items():
            closed = s["completed"] + s["cancelled"]
            completion = (s["completed"] + 1) / (closed + 2)         # Bayesian (Laplace) smoothing
            fill = (s["received"] + 50) / (s["ordered"] + 60)
            volume = min(1.0, s["completed"] / max_vol)
            score = round(100 * (0.6 * completion + 0.25 * fill + 0.15 * volume))
            out[sid] = {
                "supplier_id": sid, "name": self.suppliers[sid]["name"], "contact": self.suppliers[sid]["contact"],
                "score": score, "grade": "A" if score >= 85 else "B" if score >= 70 else "C",
                "completed": s["completed"], "cancelled": s["cancelled"], "pending": s["pending"],
                "completion_rate": round(100 * s["completed"] / closed, 1) if closed else None,
                "products_supplied": len(s["products"]), "_products": s["products"],
                "insight": self._supplier_insight(score, s, closed),
            }
        self._scores = out
        return out

    @staticmethod
    def _supplier_insight(score, s, closed):
        if closed == 0:
            return "No completed history yet — score is a neutral prior."
        if score >= 85:
            return "Highly reliable — preferred for urgent restocking."
        if score >= 70:
            return "Generally reliable — keep a small safety buffer."
        return "Frequent cancellations — use as a backup supplier."

    def best_supplier(self, pid):
        scores = self.supplier_scores()
        if not scores:
            return None, "No suppliers registered"
        prefix = self.products[pid]["sku"][:3]
        direct = [s for s in scores.values() if pid in s["_products"]]
        same_cat = [s for s in scores.values()
                    if any(self.products.get(x, {}).get("sku", "")[:3] == prefix for x in s["_products"])]
        pool, why = (direct, "has supplied this product before") if direct else \
            (same_cat, "supplies this product category") if same_cat else (list(scores.values()), "highest overall score")
        best = max(pool, key=lambda s: s["score"])
        return best, f"{best['name']} — reliability {best['score']}/100, {why}"

    # --------------------------------------------------- 3. smart reorder
    def reorder_for(self, pid, wid, qty_now=None):
        if qty_now is None:
            qty_now = next((r["quantity"] for r in self.inventory
                            if r["product_id"] == pid and r["warehouse_id"] == wid), 0)
        f = self.forecast(pid)
        share = self.warehouse_share(pid).get(wid, 0.0)
        rate = f["daily_rate"] * share
        L, R = self.settings["lead_time_days"], self.settings["cover_days"]
        z = Z_SCORES.get(self.settings["service_level"], 1.65)
        safety = z * f["sigma"] * share * math.sqrt(L)
        reorder_point = rate * L + safety
        target = rate * (L + R) + safety
        pending = self.pending.get((pid, wid), 0)
        position = qty_now + pending
        needed = position < reorder_point and rate >= 0.01
        suggested = _round_up(target - position) if needed else 0
        supplier, supplier_reason = self.best_supplier(pid)
        dl = None if rate < 0.01 else round(qty_now / rate, 1)
        return {
            "product_id": pid, "warehouse_id": wid,
            "product_name": self.products[pid]["name"], "sku": self.products[pid]["sku"],
            "price": self.products[pid]["price"],
            "warehouse_name": self.warehouses[wid]["name"], "city": self.warehouses[wid]["city"],
            "quantity": qty_now, "pending_po": pending, "daily_rate": round(rate, 2), "days_left": dl,
            "reorder_point": round(reorder_point, 1), "safety_stock": round(safety, 1),
            "needs_reorder": needed, "suggested_qty": suggested,
            "estimated_cost": round(suggested * self.products[pid]["price"], 2),
            "supplier_id": supplier["supplier_id"] if supplier else None,
            "supplier_name": supplier["name"] if supplier else None,
            "supplier_score": supplier["score"] if supplier else None,
            "reason": (f"Stock {qty_now}{f' + {pending} on order' if pending else ''} is below the reorder point "
                       f"{reorder_point:.0f} (≈{rate:.1f}/day × {L}-day lead time + safety stock {safety:.0f}). "
                       f"Order covers {L + R} days." if needed else
                       f"Stock position {position} is above the reorder point {reorder_point:.0f}."),
            "supplier_reason": supplier_reason,
        }

    def reorder_suggestions(self):
        out = [self.reorder_for(r["product_id"], r["warehouse_id"], r["quantity"]) for r in self.inventory]
        out = [r for r in out if r["needs_reorder"]]
        return sorted(out, key=lambda r: r["days_left"] if r["days_left"] is not None else 1e9)

    # -------------------------------------------------- 5. anomaly detection
    def check_quantity(self, pid, qty, exclude_order_id=None, history=None):
        hist = history if history is not None else self.qty_hist.get(pid, [])
        if len(hist) < 5:
            return {"anomaly": False, "score": 0.0, "typical": None,
                    "message": "Not enough order history to judge this quantity."}
        arr = np.array(hist, dtype=float)
        med = float(np.median(arr))
        mad = float(np.median(np.abs(arr - med))) or max(1.0, float(np.mean(np.abs(arr - med))))
        z = 0.6745 * (qty - med) / mad
        p95 = float(np.percentile(arr, 95))
        anomaly = z > 3.5 and qty > max(p95, med * 2)
        msg = (f"Unusual order: {qty} units is {qty / med:.1f}× the typical order of {med:.0f} "
               f"(95% of past orders were ≤ {p95:.0f}). Please double-check." if anomaly
               else f"Normal quantity — typical order is {med:.0f} units.")
        return {"anomaly": bool(anomaly), "score": round(float(z), 2), "typical": med, "p95": p95, "message": msg}

    def recent_anomalies(self, days=30):
        since = (self.today - timedelta(days=days)).isoformat()
        out = []
        for o in self.orders:
            if str(o["order_date"])[:10] < since:
                continue
            hist = [x["quantity"] for x in self.orders if x["product_id"] == o["product_id"] and x["order_id"] != o["order_id"]]
            chk = self.check_quantity(o["product_id"], o["quantity"], history=hist)
            if chk["anomaly"]:
                out.append({**o, "product_name": self.products[o["product_id"]]["name"],
                            "warehouse_name": self.warehouses[o["warehouse_id"]]["name"], **chk})
        return sorted(out, key=lambda x: -x["score"])

    # ------------------------------------------- 6. AI warehouse selection
    def plan_fulfillment(self, pid, qty, stock_rows):
        """
        Choose warehouse(s) for an order.
        Single warehouse: the one that keeps the MOST days of cover after shipping
        (stock left ÷ that warehouse's forecast daily demand).
        Split: take first from warehouses with the most surplus days.
        """
        rows = [r for r in stock_rows if r["quantity"] > 0]
        total = sum(r["quantity"] for r in rows)
        if total < qty:
            return None, f"Only {total} units available across all warehouses.", []

        def cover(r, after):
            rate = self.rate_at(pid, r["warehouse_id"])
            return math.inf if rate < 0.01 else after / rate

        options = []
        for r in rows:
            can = r["quantity"] >= qty
            after = r["quantity"] - qty if can else None
            options.append({"warehouse_id": r["warehouse_id"], "warehouse_name": r["warehouse_name"],
                            "city": r.get("city"), "stock": r["quantity"], "can_fulfil": can,
                            "stock_after": after, "daily_rate": round(self.rate_at(pid, r["warehouse_id"]), 2),
                            "days_cover_after": (None if not can or cover(r, after) == math.inf
                                                 else round(cover(r, after), 1))})
        full = [o for o in options if o["can_fulfil"]]
        if full:
            best = max(full, key=lambda o: (o["days_cover_after"] if o["days_cover_after"] is not None else 1e9, o["stock"]))
            others = [o for o in full if o is not best]
            dc = best["days_cover_after"]
            reason = (f"{best['warehouse_name']} keeps "
                      f"{'enough stock (no predicted demand there)' if dc is None else f'≈{dc:.0f} days of stock'} "
                      f"after this order")
            if others:
                alt = max(others, key=lambda o: o["days_cover_after"] if o["days_cover_after"] is not None else 1e9)
                adc = alt["days_cover_after"]
                reason += f", versus {'—' if adc is None else f'{adc:.0f} days'} at {alt['warehouse_name']}"
            return [(best["warehouse_id"], qty)], reason + ".", options

        # Split: pass 1 takes only each warehouse's spare stock (beyond 7 days of its own
        # predicted demand); pass 2 shares any remainder in proportion to stock left.
        alloc, remaining = {o["warehouse_id"]: 0 for o in options}, qty
        spare = {o["warehouse_id"]: max(0, int(o["stock"] - self.rate_at(pid, o["warehouse_id"]) * 7)) for o in options}
        for o in sorted(options, key=lambda o: spare[o["warehouse_id"]], reverse=True):
            take = min(spare[o["warehouse_id"]], remaining)
            alloc[o["warehouse_id"]] += take
            remaining -= take
        while remaining > 0:
            left = {o["warehouse_id"]: o["stock"] - alloc[o["warehouse_id"]] for o in options}
            total_left = sum(left.values())
            for wid, l in sorted(left.items(), key=lambda x: -x[1]):
                if remaining == 0:
                    break
                take = min(l, remaining, max(1, round(remaining * l / total_left)))
                alloc[wid] += take
                remaining -= take
        plan = [(wid, q) for wid, q in sorted(alloc.items(), key=lambda x: -x[1]) if q > 0]
        return plan, (f"No single warehouse has {qty} units, so the AI splits it across {len(plan)} warehouses — "
                      f"using each one's spare stock first so none is left without cover for next week."), options

    # --------------------------------------------------------- summaries
    def product_forecasts(self):
        out = []
        for pid, p in self.products.items():
            f = self.forecast(pid)
            stock = sum(r["quantity"] for r in self.inventory if r["product_id"] == pid)
            dl = None if f["daily_rate"] < 0.01 else round(stock / f["daily_rate"], 1)
            out.append({k: v for k, v in f.items() if k not in ("series", "sigma")} | {
                "name": p["name"], "sku": p["sku"], "price": p["price"], "total_stock": stock,
                "forecast_revenue_30": round(f["forecast_30"] * p["price"], 2), "days_left": dl,
                "risk": self.risk_level(dl, stock)})
        return sorted(out, key=lambda x: -x["forecast_30"])

    def product_detail(self, pid, horizon=30, history=60):
        f = self.forecast(pid, horizon)
        hist = self.daily[pid][-history:]
        dates_hist = [(self.today - timedelta(days=history - 1 - i)).isoformat() for i in range(history)]
        dates_fc = [(self.today + timedelta(days=i + 1)).isoformat() for i in range(horizon)]
        return {"product": self.products[pid],
                "forecast": {k: v for k, v in f.items() if k not in ("series",)},
                "history": [{"date": d, "units": int(u)} for d, u in zip(dates_hist, hist)],
                "prediction": [{"date": d, "units": round(float(u), 2)} for d, u in zip(dates_fc, f["series"])],
                "warehouses": [{"warehouse_id": w, "warehouse_name": self.warehouses[w]["name"],
                                "share_pct": round(s * 100, 1), "daily_rate": round(s * f["daily_rate"], 2)}
                               for w, s in sorted(self.warehouse_share(pid).items(), key=lambda x: -x[1])
                               if w in self.warehouses]}

    def summary(self):
        risk = self.stockout_risk()
        fc = self.product_forecasts()
        sugg = self.reorder_suggestions()
        return {
            "forecast_units_30": round(sum(f["forecast_30"] for f in fc)),
            "forecast_revenue_30": round(sum(f["forecast_revenue_30"] for f in fc), 2),
            "forecast_units_7": round(sum(f["forecast_7"] for f in fc)),
            "critical": sum(1 for r in risk if r["risk"] in ("OUT", "CRITICAL")),
            "warning": sum(1 for r in risk if r["risk"] == "WARNING"),
            "reorder_count": len(sugg),
            "reorder_value": round(sum(s["estimated_cost"] for s in sugg), 2),
            "anomalies": len(self.recent_anomalies()),
            "trending_up": [f for f in fc if f["trend"] == "UP"][:5],
            "at_risk": [r for r in risk if r["risk"] in ("OUT", "CRITICAL", "WARNING")][:6],
            "settings": self.settings,
        }
