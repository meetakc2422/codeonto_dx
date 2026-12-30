"""Wallet share: out of every ₹100 of food an outlet sells on an app, what goes on discounts, on ads and to the app, and what the client gets. Team only.

Food value = the app's daily sales + the discount the restaurant gave, which is the item and packaging total of the orders (checked against paid
statements). Discount and ads are the app's own daily figures; ads are charged with 18% GST on top. Fees and tax are only in the paid statements,
days after the sale: a day whose orders are all in a paid statement uses them, any other day uses the rate of the outlet's latest paid orders,
and the answer says how many days are which.

Nothing is guessed: an outlet without enough days, ad figures or paid orders gets no split, only what is missing (`missing`).

`past` is what this outlet's own earlier weeks say about spending more: orders a week against ads and discount rate, allowing for the trend and for
how all outlets on the app moved. It speaks only when the sign is clear (SURE), and the page uses it only inside the range already tried.

GET /api/staff/wallet-share
"""

import math
import statistics
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.cache import cache
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.metrics.models import MetricDaily
from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff
from apps.payouts.models import PayoutCycle, PayoutOrder

from . import rules

IST = ZoneInfo("Asia/Kolkata")
GST = 1.18
DAYS, MIN_DAYS = 28, 21       # the stretch the split covers, and the days in it that need every figure
LATE = 6                      # its last full day may be this old (ads come about two days late)
RATE_DAYS, RATE_ORDERS = 60, 30   # paid orders the fee and tax rates are taken from: how far back, and how many at least
WEEKS, MIN_WEEKS, PEERS = 26, 12, 8
MOVED_ADS, MOVED_DISC = 0.15, 1.5  # ads (share of the usual spend) and discount rate (points) must have varied this much to compare
SURE = 3.0                    # t value from which a sign counts as clear
KEY = "wallet-share-all"
NEED = {"sales": "Daily sales, orders or discounts", "ads": "Daily ad spend", "paid": "A recent paid statement with its orders"}
# statement sections that belong to no order: shown next to the split, never inside it
APART = {"other_charges_refunds", "hyperpure_deductions", "hyperpure_purchases", "previous_settlements", "penalties_and_other_deductions", "miscellaneous_deductions"}


def _kpis(p):
    return {rules.SALES_KPI[p]: "sales", "discount_given": "disc", "delivered_orders": "orders", "ad_spend": "ads"}


def _figures(outlets, **dates):
    q = Q()
    for p in rules.PLATFORMS:
        q |= Q(platform_id=p, kpi__code__in=_kpis(p))
    return MetricDaily.objects.filter(q, outlet__in=outlets, **dates)


def daily(outlets, day) -> dict:
    """{(outlet, app): {day: {sales, disc, orders, ads}}}"""
    out = defaultdict(lambda: defaultdict(dict))
    for o, p, k, d, v in _figures(outlets, metric_date__range=(day - timedelta(days=DAYS + LATE), day)).values_list("outlet_id", "platform_id", "kpi__code", "metric_date", "value"):
        out[(o, p)][d][_kpis(p)[k]] = float(v)
    return out


def paid(outlets, day) -> dict:
    """{(outlet, app): {day: {orders, net, fees, payout}}} from the orders of paid statements. `payout` counts cancelled orders' money too."""
    out = defaultdict(dict)
    rows = PayoutOrder.objects.filter(cycle__outlet__in=outlets, cycle__status__iexact="PAID", cycle__end_date__gte=day - timedelta(days=RATE_DAYS), order_date__isnull=False)
    done = Q(status__iexact="DELIVERED")
    for o, p, d, n, sub, pack, disc, fees, payout in rows.annotate(d=TruncDate("order_date", tzinfo=IST)).values("cycle__outlet_id", "cycle__platform_id", "d").annotate(
            n=Count("id", filter=done), sub=Sum("subtotal", filter=done), pack=Sum("packaging_charge", filter=done), disc=Sum("restaurant_discount", filter=done),
            fees=Sum("fees_total", filter=done), pay=Sum("payout")).values_list("cycle__outlet_id", "cycle__platform_id", "d", "n", "sub", "pack", "disc", "fees", "pay"):
        if n:
            out[(o, p)][d] = {"orders": n, "net": float(sub + pack - disc), "fees": float(fees), "payout": float(payout)}
    return out


def split(days: dict, bills: dict, day) -> dict:
    """One outlet on one app: {missing: [...]} or the split of its latest DAYS days in rupees."""
    base = [d for d, v in days.items() if all(k in v for k in ("sales", "disc", "orders"))]
    whole = [d for d in base if "ads" in days[d]]
    missing = []
    end = max(whole, default=None)
    fresh = lambda ds: len([d for d in ds if (day - max(ds)).days <= LATE and (max(ds) - d).days < DAYS])
    if not base or fresh(base) < MIN_DAYS:
        missing.append("sales")
    elif fresh(whole) < MIN_DAYS:
        missing.append("ads")
    n, net, fees, payout = (sum(b[k] for b in bills.values()) for k in ("orders", "net", "fees", "payout")) if bills else (0, 0, 0, 0)
    fee, other = (fees / net, (net - fees - payout) / net) if net > 0 else (0, 0)
    if n < RATE_ORDERS or net <= 0 or not 0 <= fee < 0.6 or abs(other) > 0.3:
        missing.append("paid")
    if missing:
        return {"missing": missing}
    got = [d for d in whole if (end - d).days < DAYS]
    t = {k: sum(days[d][k] for d in got) for k in ("sales", "disc", "orders", "ads")}
    food = t["sales"] + t["disc"]
    if t["sales"] <= 0 or food <= 0:
        return {"missing": ["sales"]}
    exact, fee_rs, other_rs = 0, 0.0, 0.0
    for d in got:
        b, sales = bills.get(d), days[d]["sales"]
        if b and b["orders"] == days[d]["orders"] and abs(b["net"] - sales) <= max(5, 0.02 * sales):
            exact, fee_rs, other_rs = exact + 1, fee_rs + b["fees"], other_rs + b["net"] - b["fees"] - b["payout"]
        else:
            fee_rs, other_rs = fee_rs + fee * sales, other_rs + other * sales
    ads = t["ads"] * GST
    return {"missing": [], "till": end, "from": min(got), "days": len(got), "exact": exact, "orders": round(t["orders"]), "food": food, "discount": t["disc"], "ads": ads, "fees": fee_rs,
            "other": other_rs, "keeps": t["sales"] - ads - fee_rs - other_rs, "paid_orders": n, "paid_till": max(bills)}


def apart(outlets, day) -> dict:
    """{(outlet, app): [{label, amount}]}: money in the paid statements of the last DAYS days that belongs to no order (Hyperpure, display ads, old dues)."""
    out = defaultdict(lambda: defaultdict(float))
    for o, p, secs in PayoutCycle.objects.filter(outlet__in=outlets, status__iexact="PAID", end_date__gte=day - timedelta(days=DAYS)).values_list("outlet_id", "platform_id", "breakdown"):
        for s in secs or []:
            for i in (s.get("items") or []) if s.get("id") in APART else []:
                try:
                    out[(o, p)][i.get("label") or s.get("label")] += float(i.get("value") or 0)
                except (TypeError, ValueError):
                    continue
    return {k: [{"label": lab, "amount": round(v)} for lab, v in sorted(x.items(), key=lambda y: y[1]) if abs(v) >= 1] for k, x in out.items()}


# ---------- what earlier weeks say ----------

def weekly(outlets, day) -> dict:
    """{(outlet, app): {Monday: {sales, disc, orders, ads}}}, only weeks with all seven days of every figure."""
    last = day - timedelta(days=day.weekday() + 1) if day.weekday() != 6 else day
    acc = defaultdict(lambda: defaultdict(dict))
    rows = _figures(outlets, metric_date__range=(last - timedelta(days=7 * WEEKS - 1), last)).annotate(w=TruncWeek("metric_date"))
    for o, p, k, w, n, v in rows.values("outlet_id", "platform_id", "kpi__code", "w").annotate(n=Count("id"), v=Sum("value")).values_list("outlet_id", "platform_id", "kpi__code", "w", "n", "v"):
        if n == 7:
            acc[(o, p)][w][_kpis(p)[k]] = float(v)
    return {key: {w: v for w, v in ws.items() if len(v) == 4 and v["orders"] > 0 and v["sales"] > 0} for key, ws in acc.items()}


def season(weeks: dict) -> dict:
    """{(app, Monday): how that week was for a typical outlet of the app, as a log against its own usual}"""
    per = defaultdict(list)
    for (_, p), ws in weeks.items():
        if len(ws) >= MIN_WEEKS:
            usual = statistics.mean(math.log(v["orders"]) for v in ws.values())
            for w, v in ws.items():
                per[(p, w)].append(math.log(v["orders"]) - usual)
    return {k: statistics.median(v) for k, v in per.items() if len(v) >= PEERS}


def past(ws: dict, index: dict, p: str) -> dict:
    """{weeks, ads: {...}, discount: {...}}. Each side: `says` is clear | unclear | same | few, `effect` the log change in orders per ₹1,000 of ads a week
    (with GST), or per point of discount, and the lowest and highest tried."""
    import numpy as np

    use = sorted(w for w in ws if (p, w) in index)
    out = {"weeks": len(use), "ads": {"says": "few"}, "discount": {"says": "few"}}
    if len(use) < MIN_WEEKS:
        return out
    v = [ws[w] for w in use]
    cols = {"ads": np.array([x["ads"] * GST / 1000 for x in v]), "discount": np.array([100 * x["disc"] / (x["sales"] + x["disc"]) for x in v])}
    moved = {"ads": cols["ads"].std() > MOVED_ADS * max(cols["ads"].mean(), 1e-9), "discount": cols["discount"].std() >= MOVED_DISC}
    for k, c in cols.items():
        out[k] = {"says": "unclear" if moved[k] else "same", "low": round(float(c.min()), 2), "high": round(float(c.max()), 2)}
    names = [k for k in cols if moved[k]]
    if not names:
        return out
    n = len(use)
    X = np.column_stack([np.ones(n), *(cols[k] for k in names), np.linspace(0, 1, n), [index[(p, w)] for w in use]])
    y = np.array([math.log(x["orders"]) for x in v])
    b, _, rank, _ = np.linalg.lstsq(X, y, rcond=None)
    if rank < X.shape[1]:
        return out
    resid = y - X @ b
    se = np.sqrt(np.diag(float(resid @ resid) / (n - X.shape[1]) * np.linalg.inv(X.T @ X)))
    for i, k in enumerate(names, 1):
        if b[i] > 0 and se[i] > 0 and b[i] / se[i] >= SURE:
            out[k].update(says="clear", effect=round(float(b[i]), 5))
    return out


def build(today=None) -> dict:
    today = today or timezone.localdate()
    day = today - timedelta(days=1)
    outlets = list(BrandOutlet.objects.filter(is_active=True, brand__is_active=True, brand__client__is_active=True, brand__client__is_demo=False)
                   .select_related("brand__client", "zomato").order_by("outlet_name"))
    figures, bills, extra, weeks = daily(outlets, day), paid(outlets, day), apart(outlets, day), weekly(outlets, day)
    index, rows = season(weeks), []
    for o in outlets:
        for p, res in (("zomato", o.zomato_id), ("swiggy", o.swiggy_id)):
            key = (o.id, p)
            if key not in figures and (not res or p == "zomato" and o.zomato.is_dining):  # not on this app, or a dine-in listing
                continue
            x = split(figures.get(key, {}), bills.get(key, {}), day)
            row = {"id": o.id, "platform": p, "brand": o.brand.name, "area": o.area or o.outlet_name or "", "city": o.city or "", "client": o.brand.client.name, "team": o.brand.client.team or "",
                   **{k: round(v) if isinstance(v, float) else v for k, v in x.items()}}
            if not x["missing"]:
                row |= {"apart": extra.get(key, []), "past": past(weeks.get(key, {}), index, p)}
            rows.append(row)
    return {"need": NEED, "days": DAYS, "outlets": rows}


@api_view(["GET"])
@permission_classes([IsStaff])
def wallet_share(request):
    d = cache.get(KEY) if settings.RESPONSE_CACHE else None
    if d is None:
        d = build()
        if settings.RESPONSE_CACHE:
            cache.set(KEY, d, 600)
    return Response(d)
