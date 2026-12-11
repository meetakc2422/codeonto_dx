"""The daily snapshot: yesterday at a glance, for the pop-up that opens on the Overview.

Sales (against the same weekday over the last weeks), each platform's share, the reviews that came in, and the money that leaked
(discounts, cancelled orders, ad spend). The figures come from the same tables as the rest of the dashboard; the sales line is
the same one the Export report uses (Zomato's "Sales" plus Swiggy's "Net Sales").
"""

import statistics
from datetime import date, timedelta

from django.db.models import Count, Q, Sum
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets.access import get_brand, in_scope, is_staff, outlet_ids
from apps.outlets.models import BrandOutlet
from apps.reviews.models import Review

from .models import MetricDaily
from .report import SALES_SOURCES

OUTLIER_X, OUTLIER_MIN = 6, 10000  # a reading is ignored when it is over 6 times that outlet's own usual level and ₹10,000 above it
WEEKS = 5  # the bars: the day itself and the same weekday over the four weeks before it


def _sales(outlets, plat, s, e) -> float:
    code = dict(SALES_SOURCES).get(plat)
    if not code:
        return 0.0
    v = MetricDaily.objects.filter(outlet_id__in=outlets, platform_id=plat, kpi__code=code, metric_date__range=(s, e)).aggregate(v=Sum("value"))["v"]
    return float(v or 0)


def _pairs(outlets, plats, day) -> dict:
    """Sales of one day per (outlet, platform): the unit the day-to-day comparison is made on."""
    out: dict[tuple, float] = {}
    for plat, code in SALES_SOURCES:
        if plat not in plats:
            continue
        rows = MetricDaily.objects.filter(outlet_id__in=outlets, platform_id=plat, kpi__code=code, metric_date=day).values("outlet_id").annotate(v=Sum("value"))
        for r in rows:
            out[(r["outlet_id"], plat)] = float(r["v"] or 0)
    return out


def _kpi_sum(outlets, codes, day, platform=None) -> float:
    q = MetricDaily.objects.filter(outlet_id__in=outlets, kpi__code__in=codes, metric_date=day)
    if platform:
        q = q.filter(platform_id=platform)
    return float(q.aggregate(v=Sum("value"))["v"] or 0)


def _pct(cur, prev):
    return None if not prev else round((cur - prev) / prev * 100, 1)


@api_view(["GET"])
def brand_snapshot(request, brand_id):
    brand = get_brand(request.user, brand_id)
    qp = request.query_params
    # a client sees only what its pages allow: no Sales Performance, no snapshot (every card but reviews is sales)
    from apps.billing.access import unlocked

    can = (lambda code: True) if is_staff(request.user) else (lambda code: unlocked(brand.client, code))
    if not can("marketplace_sales"):
        return Response({"empty": True})
    # the whole client: every active outlet of every active brand mapped to it (limited to what this login may see)
    # a client login: its own client. A Codeonto admin login has no single client, so it is every client's outlets together
    scope = BrandOutlet.objects.filter(brand__is_active=True, brand__client__is_active=True, is_active=True).select_related("brand")
    if is_staff(request.user):
        scope = scope.filter(brand__client__is_demo=False)  # the sample client's made-up numbers do not belong in a total of real clients
    else:
        scope = scope.filter(brand__client_id=brand.client_id)
    scope_rows = list(in_scope(scope, request.user, "id"))
    outlets = {o.id for o in scope_rows}
    brand_names = sorted({o.brand.name for o in scope_rows})
    if outlet_ids(qp.get("outlet_id")):
        outlets &= set(outlet_ids(qp.get("outlet_id")))
    platform = qp.get("platform") or None
    plats = [p for p, _ in SALES_SOURCES if not platform or platform == p]

    cache: dict = {}

    def pairs(d):
        if d not in cache:
            cache[d] = _pairs(outlets, plats, d)
        return cache[d]

    # the day: yesterday, or the latest earlier day that has any sales
    day = date.today() - timedelta(days=1)
    for _ in range(45):
        if sum(pairs(day).values()) > 0:
            break
        day -= timedelta(days=1)
    else:
        return Response({"empty": True})

    # like for like: every day is added up over the same outlet+platform pairs that reported on `day`, so a client whose data is
    # missing or half loaded on one of the days does not make that day look like a crash or a spike
    ref = set(pairs(day))
    days = [day - timedelta(days=7 * i) for i in range(WEEKS)]
    adj_cache: dict = {}
    flagged: list = []

    def adjusted(d) -> dict:
        """Each pair's sales for day d, with a reading far above that pair's own usual level (a bad import, say a month's total stored on one
        day) replaced by its usual level, so one wrong row cannot make a whole day look like a record."""
        if d not in adj_cache:
            out = {}
            for k in ref:
                v = pairs(d).get(k)
                if v is None:
                    continue
                usual = sorted(x for x in (pairs(x).get(k) for x in days) if x)
                if len(usual) >= 3:
                    med = statistics.median(usual)
                    if med > 0 and v > OUTLIER_X * med and v - med >= OUTLIER_MIN:
                        flagged.append({"outlet_id": k[0], "platform": k[1], "date": d.isoformat(), "value": round(v, 2), "usual": round(med, 2)})
                        v = med
                out[k] = v
            adj_cache[d] = out
        return adj_cache[d]

    def day_sales(d, plat=None):
        return sum(v for k, v in adjusted(d).items() if plat is None or k[1] == plat)

    bars = [{"date": d.isoformat(), "sales": round(day_sales(d), 2)} for d in reversed(days)]
    cur, prev = bars[-1]["sales"], bars[-2]["sales"]
    usual = [b["sales"] for b in bars[:-1] if b["sales"] > 0]
    by_platform = []
    for p in plats:
        c, w = day_sales(day, p), day_sales(day - timedelta(days=7), p)
        if c or w:
            by_platform.append({"platform": p, "sales": round(c, 2), "last_week": round(w, 2), "change": _pct(c, w)})
    by_platform.sort(key=lambda r: -r["sales"])

    # outlets: who gained and who dropped against the same weekday last week (in rupees, so a tiny outlet's big percentage doesn't crowd out the real movers).
    # Only outlets that reported on the day: one with no reading at all is a data gap (reports arrive late), not a proven drop
    def per_outlet(d):
        out: dict[int, float] = {}
        for (oid, _), v in adjusted(d).items():
            out[oid] = out.get(oid, 0.0) + v
        return out

    now_o, was_o = per_outlet(day), per_outlet(day - timedelta(days=7))
    moves = [(oid, now_o[oid], was_o.get(oid, 0.0)) for oid in now_o]
    many = len(brand_names) > 1
    names = {o.id: " · ".join(x for x in ((o.brand.name if many else ""), o.outlet_name, o.area) if x) for o in scope_rows}
    row = lambda m: {"name": names.get(m[0], f"Outlet {m[0]}"), "sales": round(m[1], 2), "last_week": round(m[2], 2), "diff": round(m[1] - m[2], 2), "change": _pct(m[1], m[2])}
    ups = sorted((m for m in moves if m[1] - m[2] > 0), key=lambda m: m[2] - m[1])[:3]
    downs = sorted((m for m in moves if m[1] - m[2] < 0), key=lambda m: m[1] - m[2])[:3]
    outlet_card = {"count": len(outlets), "reporting": len(now_o), "up": [row(m) for m in ups], "down": [row(m) for m in downs], "compared": bool(was_o)}
    ignored = [{**f, "outlet": names.get(f["outlet_id"], f"Outlet {f['outlet_id']}")} for f in flagged[:5]]

    reviews = Review.objects.filter(outlet_id__in=outlets, reviewed_at__date=day)
    if platform:
        reviews = reviews.filter(platform_id=platform)
    rv = reviews.aggregate(total=Count("id"), positive=Count("id", filter=Q(rating__gte=4)), negative=Count("id", filter=Q(rating__lte=2)))
    pending = Review.objects.filter(outlet_id__in=outlets, reply_status="pending")
    if platform:
        pending = pending.filter(platform_id=platform)

    # each leak comes from a page: one the client can't open is left out (None)
    leak = {"discounts": _kpi_sum(outlets, ["discount_given"], day, platform) if can("marketplace_discounts") else None,
            "cancelled": _kpi_sum(outlets, ["cancellation_loss"], day, platform) if can("marketplace_ops") else None,
            "ads": _kpi_sum(outlets, ["ad_spend"], day, platform) if can("marketplace_ads") else None}
    return Response({
        "empty": False, "client": "All clients" if is_staff(request.user) else brand.client.name, "brands": brand_names, "outlet_count": len(outlets), "date": day.isoformat(), "weekday": day.strftime("%A"),
        "ignored": ignored if is_staff(request.user) else [],  # for us to check; a client can do nothing with it
        "sales": {"value": round(cur, 2), "last_week": round(prev, 2), "change": _pct(cur, prev), "usual": round(sum(usual) / len(usual), 2) if usual else None, "bars": bars},
        "orders": {"value": int(_kpi_sum(outlets, ["delivered_orders"], day, platform))},
        "platforms": by_platform, "outlets": outlet_card,
        "reviews": {**rv, "pending": pending.count()} if can("reviews") else None,
        "leakage": {**{k: (round(v, 2) if v is not None else None) for k, v in leak.items()}, "total": round(sum(v for v in leak.values() if v), 2)},
    })
