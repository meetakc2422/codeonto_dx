from collections import defaultdict
from datetime import date, datetime, time, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets.access import get_brand, in_scope, outlet_ids
from apps.billing.access import require_module

from .models import StockOut
from apps.metrics.http_cache import cached_get


IST = ZoneInfo("Asia/Kolkata")
# the ₹ estimate stays out of the Excel export while it is hidden on the page (see SHOW_STOCK_LOSS in app.js)
EXPORT_LOSS = False
MEAL_LABELS = {"Snacks": "Evening Snacks", "Late Night": "Late Night Dinner"}
MEALS = ["Breakfast", "Lunch", "Evening Snacks", "Dinner", "Late Night Dinner"]
# out longer than this = most likely taken off the menu on purpose; listed apart so it doesn't swamp the real stock-outs
LONG_OFF_DAYS = 3


MEAL_HOURS = {"Breakfast": (5, 12), "Lunch": (12, 16), "Evening Snacks": (16, 19), "Dinner": (19, 23), "Late Night Dinner": (23, 29)}


def _meal_hits(r, lo, hi, now) -> set:
    a = max(r.first_detected_at.astimezone(IST), lo)
    b = min((r.restored_at or now).astimezone(IST), hi)
    hit = set()
    if b <= a:
        return hit
    d = a.date() - timedelta(days=1)
    while d <= b.date():  # per day: only the first meal it was out in, so it isn't repeated down the day
        base = datetime.combine(d, time.min, tzinfo=IST)
        for m, (h1, h2) in MEAL_HOURS.items():
            if base + timedelta(hours=h1) < b and base + timedelta(hours=h2) > a:
                hit.add(m)
                break
        d += timedelta(days=1)
    return hit


def _range_bounds(start: date, end: date):
    now = datetime.now(IST)
    # the meal day runs 5 am to 5 am (Late Night Dinner, 11 pm - 5 am, belongs to the day it started)
    return datetime.combine(start, time(5), tzinfo=IST), min(datetime.combine(end + timedelta(days=1), time(5), tzinfo=IST), now), now


def _meal_state(rows, start: date, end: date) -> dict:
    """meal -> stock-outs that were out during that meal's hours on any day of the period (never past now)."""
    lo, hi, now = _range_bounds(start, end)
    out = defaultdict(int)
    for r in rows:
        for m in _meal_hits(r, lo, hi, now):
            out[m] += 1
    return out


def _meal(s: StockOut) -> str:
    return MEAL_LABELS.get(s.mealtime, s.mealtime)


# the outlets' own city text is messy (Bengaluru Urban, Delhi_NCR, Chennai Corporation...): group it into metros
METROS = {"bangalore": "Bengaluru", "bengaluru": "Bengaluru", "chennai": "Chennai", "delhi": "Delhi NCR", "gurugram": "Delhi NCR",
          "gurgaon": "Delhi NCR", "noida": "Delhi NCR", "ghaziabad": "Delhi NCR", "faridabad": "Delhi NCR", "mumbai": "Mumbai",
          "thane": "Mumbai", "navi mumbai": "Mumbai", "hyderabad": "Hyderabad", "secunderabad": "Hyderabad", "pune": "Pune",
          "kolkata": "Kolkata"}


def metro(city: str) -> str:
    c = (city or "").strip().lower().replace("_", " ")
    for key, name in METROS.items():
        if key in c:
            return name
    return (city or "").strip().replace("_", " ").title() or "Other"


def _period_start(qp) -> date:
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    return date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)


def _long_cutoff():
    return datetime.now(IST) - timedelta(days=LONG_OFF_DAYS)


def _json(s: StockOut, loss=None, start: date | None = None, hours=None) -> dict:
    return {"period_minutes": None if hours is None else round(hours * 60),  # time out inside the selected period only
            "earlier": bool(start and s.log_date < start),
            "long_off": bool(s.is_active and s.first_detected_at and s.first_detected_at < _long_cutoff()),
            "lost": None if loss is None else round(loss), "city": metro(s.outlet.city), "id": s.id, "item_name": s.item_name, "category": s.category, "platform": s.platform_id,
            "outlet_id": s.outlet_id, "outlet_name": s.outlet.display_name,
            "mealtime": _meal(s), "is_active": s.is_active, "back_at": s.back_at, "first_detected_at": s.first_detected_at,
            "restored_at": s.restored_at, "downtime_minutes": s.downtime_minutes}


def _filtered(request, brand_id, live=None):
    """The stock-outs the request asks for. A period shows the ones that overlap it; `live` ignores the dates and keeps only the
    ones open right now (what "out right now" means whatever period is picked). By default the lists for those tabs are live."""
    require_module(request.user, get_brand(request.user, brand_id), "stock_outs")
    qp = request.query_params
    if live is None:
        live = qp.get("status") in ("out", "active", "long")
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    # A stock-out is dated by the day it started; show every one that overlaps the range:
    # started by the end date, and still out or came back on/after the start date
    in_range = Q(is_active=True) if live else Q(log_date__lte=end) & (Q(is_active=True) | Q(restored_at__date__gte=start))
    qs = in_scope(StockOut.objects.filter(in_range, outlet__brand_id=brand_id), request.user).select_related("outlet__brand")
    qs = qs.exclude(platform_id="zomato", category="")  # Zomato add-ons and modifiers carry no category: they are not dishes
    if outlet_ids(qp.get("outlet_id")):
        qs = qs.filter(outlet_id__in=outlet_ids(qp.get("outlet_id")))
    if qp.get("platform"):
        qs = qs.filter(platform_id=qp["platform"])
    if qp.get("mealtime"):  # out during that meal's hours somewhere in the period
        end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
        lo, hi, now = _range_bounds(start, end)
        ids = [r.id for r in qs if qp["mealtime"] in _meal_hits(r, lo, hi, now)]
        qs = qs.filter(id__in=ids)
    return qs, qp


def _best_seller_ids(rows) -> set:
    """The stock-outs (their ids) of dishes that are best sellers at their own outlet on their own app: the list the loss estimate uses."""
    from .loss import best_sellers, service_day

    outlets, today = defaultdict(set), service_day(datetime.now(IST))
    for r in rows:
        outlets[r.platform_id].add(r.outlet_id)
    top = {plat: best_sellers(ids, today, plat) for plat, ids in outlets.items()}
    return {r.id for r in rows if r.item_name in top[r.platform_id].get(r.outlet_id, ())}


def _status(qs, qp):
    """The list's status tabs. 'All' and 'Out now' leave out items off for days (their own tab)."""
    st, long_q = qp.get("status"), Q(is_active=True, first_detected_at__lt=_long_cutoff())
    if st == "out":  # every item out now (the page splits them itself)
        return qs.filter(is_active=True)
    if st == "active":
        return qs.filter(is_active=True).exclude(long_q)
    if st == "best":  # every best seller that was out in the period: still out, back again, or off for days
        return qs.filter(id__in=_best_seller_ids(list(qs)))
    if st == "restored":
        return qs.filter(is_active=False)
    if st == "long":
        return qs.filter(long_q)
    if st == "earlier":  # still out, started before the period (the ones off for days have their own tab)
        return qs.filter(is_active=True, log_date__lt=_period_start(qp)).exclude(long_q)
    if st == "new":  # started in the period
        return qs.filter(log_date__gte=_period_start(qp))
    return qs


def _losses(rows: list, qp) -> dict:
    """stock-out id -> (hours out inside the period, ₹ of usual sales missed or None when the item has no sales history).
    The ₹ part is the same estimate as the item scorecard. It reads order history for every row, so it is only built when
    asked for (?loss=1); the page does not show it. The hours are cheap and the list always needs them."""
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    since = datetime.combine(start, time.min, tzinfo=IST)
    until = datetime.combine(end + timedelta(days=1), time.min, tzinfo=IST)
    if not qp.get("loss"):
        out = {}
        for s in rows:
            a, b = max(s.first_detected_at, since), min(s.restored_at or s.last_detected_at, until)
            out[s.id] = (max(0.0, (b - a).total_seconds() / 3600), None)
        return out
    from apps.insights.api import stockout_losses

    return {s.id: (hours, loss) for s, hours, loss in stockout_losses(rows, end, since, until)[0]}


@api_view(["GET"])
def brand_stock_outs(request, brand_id):
    qs, qp = _filtered(request, brand_id)
    qs = _status(qs, qp)
    if qp.get("q"):
        qs = qs.filter(item_name__icontains=qp["q"])
    offset, limit = int(qp.get("offset", 0)), min(int(qp.get("limit", 50)), 5000)
    rows = list(qs[offset:offset + limit])
    losses = _losses(rows, qp)
    start = _period_start(qp)
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    lo, hi, now = _range_bounds(start, end)
    best = _best_seller_ids(rows)
    # in_period: the lists of what is out now ignore the dates, so say which of them the dates cover
    return Response([{**_json(s, losses[s.id][1], start, losses[s.id][0]), "best_seller": s.id in best, "in_period": s.log_date <= end, "range_meals": sorted(_meal_hits(s, lo, hi, now))} for s in rows])


ORDER_LOSS_CACHE_SEC = 120  # the loss figures move slowly; a short cache keeps repeat views fast and the database calm


def _order_based_loss(request, brand_id, qp, qs, start: date, end: date, live_qs=None) -> dict:
    """Best sellers out now with their estimated loss today, the estimate for the whole period, and orders rejected for stock
    in the period (all from order history, for Zomato and Swiggy). Never raises: when there is no order history yet, or anything
    goes wrong, the page just doesn't get these."""
    try:
        import hashlib

        from django.core.cache import cache

        from apps.outlets.models import BrandOutlet

        from .loss import period_loss, rejected_for_stock, top_sellers_out

        plats = [qp["platform"]] if qp.get("platform") in ("zomato", "swiggy") else ["zomato", "swiggy"] if not qp.get("platform") else []
        if not plats:
            return {"top_sellers_out": None, "stock_rejections": None}
        outlets = in_scope(BrandOutlet.objects.filter(brand_id=brand_id), request.user, field="id")
        if outlet_ids(qp.get("outlet_id")):
            outlets = outlets.filter(id__in=outlet_ids(qp.get("outlet_id")))
        ids = list(outlets.values_list("id", flat=True))
        live_qs = qs if live_qs is None else live_qs  # what is out right now does not depend on the period
        active = list(live_qs.filter(is_active=True, platform_id__in=plats).exclude(first_detected_at__lt=_long_cutoff()))
        # what the answer depends on: the outlets, platforms and dates, and which stock-outs are open right now
        long_eps = list(live_qs.filter(is_active=True, platform_id__in=plats, first_detected_at__lt=_long_cutoff()))
        sig = f"{sorted(ids)}|{plats}|{start}|{end}|{len(active)}|{max((x.id for x in active), default=0)}|{len(long_eps)}|{max((x.id for x in long_eps), default=0)}"
        key = "ob_loss:" + hashlib.md5(sig.encode()).hexdigest()
        hit = cache.get(key)
        if hit is not None:
            return hit
        now = datetime.now(IST)
        period = period_loss(list(qs.filter(platform_id__in=plats)), start, end, now, _long_cutoff())
        out = {"top_sellers_out": top_sellers_out(active, now), "period_loss": period, "stock_rejections": rejected_for_stock(ids, start, end),
               "long_off_top_sellers": _long_off_top_sellers(long_eps, plats, now)}
        cache.set(key, out, ORDER_LOSS_CACHE_SEC)
        return out
    except Exception:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).exception("order-based stock-out loss failed")
        return {"top_sellers_out": None, "stock_rejections": None}


def _long_off_top_sellers(episodes, plats, now) -> list[dict]:
    """Best sellers that have been off for days: the ones an owner most wants to hear about (removed on purpose, or really out?)."""
    from .loss import best_sellers, service_day

    found: dict[str, dict] = {}
    today = service_day(now)
    for plat in plats:
        eps = [e for e in episodes if e.platform_id == plat]
        if not eps:
            continue
        top = best_sellers({e.outlet_id for e in eps}, today, plat)
        for e in eps:
            if e.item_name in top.get(e.outlet_id, ()):
                t = found.setdefault(e.item_name, {"item_name": e.item_name, "outlet_ids": set(), "days": 0})
                t["outlet_ids"].add(e.outlet_id)
                t["days"] = max(t["days"], (now - e.first_detected_at).days)
    rows = [{"item_name": t["item_name"], "outlets": len(t["outlet_ids"]), "days": t["days"]} for t in found.values()]
    return sorted(rows, key=lambda r: (-r["outlets"], -r["days"]))[:12]


@api_view(["GET"])
@cached_get(60)
def stock_outs_summary(request, brand_id):
    qs, qp = _filtered(request, brand_id)
    live_qs, _ = _filtered(request, brand_id, live=True)  # "out right now" is the same whatever period is picked
    totals = qs.aggregate(events=Count("id"), active=Count("id", filter=Q(is_active=True)),
                          restored=Count("id", filter=Q(is_active=False)),
                          avg_downtime=Avg("downtime_minutes"))
    totals["avg_downtime"] = round(float(totals["avg_downtime"])) if totals["avg_downtime"] is not None else None
    totals["active"] = live_qs.count()
    start = _period_start(qp)
    meal_counts, meal_out = defaultdict(int), defaultdict(int)  # started in the period / out right now (not off for days)
    for r in qs.filter(log_date__gte=start).values("mealtime").annotate(count=Count("id")):
        meal_counts[MEAL_LABELS.get(r["mealtime"], r["mealtime"])] += r["count"]
    for r in (live_qs.exclude(first_detected_at__lt=_long_cutoff())
              .values("mealtime").annotate(count=Count("id"))):
        meal_out[MEAL_LABELS.get(r["mealtime"], r["mealtime"])] += r["count"]
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    rows = list(qs)  # one fetch, used for the meal counts, the hours and the per-item totals below
    cutoff = _long_cutoff()
    meal_state = _meal_state([r for r in rows if not (r.is_active and r.first_detected_at and r.first_detected_at < cutoff)], start, end)
    losses = _losses(rows, qp)
    lost = [v[1] for v in losses.values() if v[1] is not None]
    by_item = defaultdict(lambda: {"lost": 0.0, "hours": 0.0, "outlets": set(), "out_now": 0})
    for s in rows:
        hours, loss = losses[s.id]
        d = by_item[s.item_name]
        d["lost"] += loss or 0
        d["hours"] += hours
        d["outlets"].add(s.outlet_id)
    for name, n in live_qs.order_by().values_list("item_name").annotate(n=Count("id")):
        if name in by_item:
            by_item[name]["out_now"] = n
    live_by_outlet = dict(live_qs.order_by().values_list("outlet_id").annotate(n=Count("id")))
    by_outlet = {r["outlet_id"]: {"outlet_id": r["outlet_id"], "outlet": f"{r['outlet__outlet_name']}", "active": live_by_outlet.get(r["outlet_id"], 0), "events": r["events"]}
                 for r in qs.order_by().values("outlet_id", "outlet__outlet_name").annotate(events=Count("id"))}
    for r in live_qs.order_by().values("outlet_id", "outlet__outlet_name").distinct():  # out right now but nothing else in the period
        by_outlet.setdefault(r["outlet_id"], {"outlet_id": r["outlet_id"], "outlet": f"{r['outlet__outlet_name']}", "active": live_by_outlet.get(r["outlet_id"], 0), "events": 0})
    by_outlet = sorted(by_outlet.values(), key=lambda o: (-o["active"], -o["events"]))
    top = sorted(by_item.items(), key=lambda kv: -kv[1]["lost"])
    return Response({
        **totals,
        **_order_based_loss(request, brand_id, qp, qs, start, end, live_qs),
        "lost_sales": round(sum(lost)),
        "lost_unpriced": len(losses) - len(lost),  # stock-outs of items with no sales history: no ₹ estimate
        "top_losses": [{"item_name": k, "lost": round(d["lost"]), "hours": round(d["hours"], 1), "outlets": len(d["outlets"]),
                        "out_now": d["out_now"]} for k, d in top[:5] if d["lost"] >= 1],
        "outlets_affected": live_qs.values("outlet_id").distinct().count(),
        "earlier": live_qs.filter(log_date__lt=start).exclude(first_detected_at__lt=_long_cutoff()).count(),  # still out, started before the period
        "long_off": live_qs.filter(first_detected_at__lt=_long_cutoff()).count(),
        "long_off_days": LONG_OFF_DAYS,
        "by_meal": [{"meal": m, "count": meal_state.get(m, 0), "new": meal_counts.get(m, 0), "out": meal_out.get(m, 0)} for m in MEALS],
        "top_items": list(qs.values("item_name").annotate(count=Count("id")).order_by("-count")[:8]),
        "by_outlet": by_outlet,
    })



def _local(ts):
    """Excel has no time zones: write India time as a plain date-time."""
    return ts.astimezone(IST).replace(tzinfo=None) if ts else None


@api_view(["GET"])
def stock_outs_export(request, brand_id):
    """The stock-outs the page is showing, as an Excel workbook of insights: totals, by meal, by dish and by outlet (hours out)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    qs, qp = _filtered(request, brand_id)
    qs = _status(qs, qp)
    if qp.get("q"):
        qs = qs.filter(item_name__icontains=qp["q"])
    rows = list(qs.select_related("outlet__brand").order_by("-first_detected_at")[:50000])
    now = datetime.now(IST)
    start = _period_start(qp)
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    lo, hi, _ = _range_bounds(start, end)

    best_only = qp.get("status") == "best"
    inside = {k: v[0] for k, v in _losses(rows, {k: qp[k] for k in ("start", "end") if qp.get(k)}).items()} if best_only else {}

    def hours(r):  # how long it has been out (still counting when it is not back yet); for best sellers only the part inside the dates, as on the page
        if best_only:
            return inside[r.id]
        return max(((r.restored_at or now) - r.first_detected_at).total_seconds() / 3600, 0)

    def hm(h):
        return f"{int(h)}h {int(round((h - int(h)) * 60))}m"

    def group(key):
        out = {}
        for r in rows:
            d = out.setdefault(key(r), {"events": 0, "now": 0, "hours": 0.0, "longest": 0.0, "items": set(), "outlets": set()})
            h = hours(r)
            d["events"] += 1
            d["now"] += bool(r.is_active)
            d["hours"] += h
            d["longest"] = max(d["longest"], h)
            d["items"].add(r.item_name)
            d["outlets"].add(r.outlet_id)
        return out

    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    total_h = sum(hours(r) for r in rows)
    ws.append(["Measure", "Value"])
    for k, v in [
        ("Period", f"{start.isoformat()} to {end.isoformat()}"),
        ("Stock-outs", len(rows)),
        ("Out right now", sum(bool(r.is_active) for r in rows)),
        ("Back in stock", sum(not r.is_active for r in rows)),
        ("Different dishes affected", len({r.item_name for r in rows})),
        ("Outlets affected", len({r.outlet_id for r in rows})),
        ("Total hours out", round(total_h, 1)),
        ("Average time out", hm(total_h / len(rows)) if rows else "—"),
        ("Longest out", hm(max((hours(r) for r in rows), default=0))),
    ]:
        ws.append([k, v])
    ws.append([])
    ws.append(["Meal", "Stock-outs (first meal out in)", "Hours out"])
    meals = defaultdict(lambda: [0, 0.0])
    for r in rows:
        for m in _meal_hits(r, lo, hi, now) or {_meal(r)}:
            meals[m][0] += 1
            meals[m][1] += hours(r)
    for m in MEALS:
        ws.append([m, meals[m][0], round(meals[m][1], 1)])
    ws.append([])
    ws.append(["Platform", "Stock-outs", "Hours out"])
    for plat, d in sorted(group(lambda r: r.platform_id).items()):
        ws.append([str(plat).title(), d["events"], round(d["hours"], 1)])

    best = None
    if best_only:  # the answer to "which best sellers went out of stock this month, how often and for how long"
        from .loss import WINDOW_DAYS, service_day, units_sold

        sold = {plat: units_sold({r.outlet_id for r in rows if r.platform_id == plat}, service_day(now), plat) for plat in {r.platform_id for r in rows}}
        best = wb.create_sheet("Best sellers", 0)
        best.append(["Dish", "Category", "Outlet", "Platform", "Best seller rank at outlet", f"Units sold (last {WINDOW_DAYS} days)", "Times out", "Total hours out", "Avg time out", "Longest out", "Last went out", "Now"])
        first = {}
        for r in rows:  # newest first, so the first one seen is the last time it went out
            first.setdefault((r.item_name, r.outlet_id, r.platform_id), r)
        for key, d in sorted(group(lambda r: (r.item_name, r.outlet_id, r.platform_id)).items(), key=lambda kv: (-kv[1]["events"], -kv[1]["hours"], kv[0][0])):
            r = first[key]
            best.append([r.item_name, r.category, r.outlet.display_name.split(" · ", 1)[-1], str(r.platform_id).title(), *sold[r.platform_id].get((r.outlet_id, r.item_name), (None, None)), d["events"], round(d["hours"], 1),
                         hm(d["hours"] / d["events"]), hm(d["longest"]), _local(r.first_detected_at), "Out of stock" if d["now"] else "Back in stock"])
        for row in best.iter_rows(min_row=2, min_col=11, max_col=11):
            row[0].number_format = "dd mmm yyyy, h:mm AM/PM"

    dish = wb.create_sheet("By dish")
    dish.append(["Item", "Category", "Times out", "Out now (outlets)", "Outlets affected", "Total hours out", "Avg time out", "Longest out"])
    cat = {r.item_name: r.category for r in rows}
    for name, d in sorted(group(lambda r: r.item_name).items(), key=lambda kv: (-kv[1]["hours"], kv[0])):
        dish.append([name, cat.get(name, ""), d["events"], d["now"], len(d["outlets"]), round(d["hours"], 1),
                     hm(d["hours"] / d["events"]), hm(d["longest"])])

    outlet = wb.create_sheet("By outlet")
    outlet.append(["Outlet", "Platform", "Dishes affected", "Stock-outs", "Out now", "Total hours out", "Avg time out", "Longest out"])
    info = {r.outlet_id: (r.outlet.display_name.split(" · ", 1)[-1], r.platform_id) for r in rows}
    for oid, d in sorted(group(lambda r: r.outlet_id).items(), key=lambda kv: (-kv[1]["now"], -kv[1]["hours"])):
        outlet.append([info[oid][0], str(info[oid][1]).title(), len(d["items"]), d["events"], d["now"], round(d["hours"], 1),
                       hm(d["hours"] / d["events"]), hm(d["longest"])])

    # ---- by city and outlet (with the subzone and the best sellers) and day by day
    from .loss import best_sellers, service_day

    by_plat = defaultdict(set)
    for r in rows:
        by_plat[r.platform_id].add(r.outlet_id)
    top = {}
    for plat, ids in by_plat.items():  # the outlet's own best sellers, as the dashboard works them out from its order history
        for oid, names in best_sellers(ids, service_day(now), plat).items():
            top[(oid, plat)] = names
    is_top = lambda r: r.item_name in top.get((r.outlet_id, r.platform_id), ())
    aware = lambda t: t if t.tzinfo else t.replace(tzinfo=IST)
    place = {}
    for r in rows:
        o = r.outlet
        place[(r.outlet_id, r.platform_id)] = ((o.city or "Unknown").strip(), (o.area or "").strip(), o.display_name.split(" · ", 1)[-1])

    groups = defaultdict(list)
    for r in rows:
        groups[(r.outlet_id, r.platform_id)].append(r)
    cityws = wb.create_sheet("By city & outlet")
    cityws.append(["City", "Subzone", "Outlet", "Platform", "Dishes affected", "Stock-outs", "Out now", "Total hours out", "Avg time out",
                   "Best sellers affected", "Best sellers out longest (hours)"])
    totals_rows = []
    by_city = defaultdict(list)
    for key in groups:
        by_city[place[key][0]].append(key)
    grand = [0, 0, 0, 0.0, 0]
    for city in sorted(by_city):
        sub = [0, 0, 0, 0.0, 0]
        for key in sorted(by_city[city], key=lambda k: (place[k][1].lower(), place[k][2].lower(), str(k[1]))):
            g = groups[key]
            h = sum(hours(r) for r in g)
            best_h = defaultdict(float)
            for r in g:
                if is_top(r):
                    best_h[r.item_name] += hours(r)
            cityws.append([city, place[key][1], place[key][2], str(key[1]).title(), len({r.item_name for r in g}), len(g), sum(bool(r.is_active) for r in g),
                           round(h, 1), hm(h / len(g)), len(best_h),
                           "; ".join(f"{n} ({v:.0f})" for n, v in sorted(best_h.items(), key=lambda kv: -kv[1])[:5])])
            for i, v in enumerate((len({r.item_name for r in g}), len(g), sum(bool(r.is_active) for r in g), h, len(best_h))):
                sub[i] += v
        cityws.append([city, "", f"{city} total ({len(by_city[city])} outlet{'' if len(by_city[city]) == 1 else 's'})", "", sub[0], sub[1], sub[2], round(sub[3], 1),
                       hm(sub[3] / sub[1]) if sub[1] else "—", sub[4], ""])
        totals_rows.append(cityws.max_row)
        for i in range(5):
            grand[i] += sub[i]
    cityws.append(["", "", "All outlets", "", grand[0], sum(len(g) for g in groups.values()), grand[2], round(grand[3], 1), "", grand[4], ""])
    totals_rows.append(cityws.max_row)
    for n in totals_rows:
        for c in cityws[n]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="EEF2F7")

    dayws = wb.create_sheet("Day wise")
    dayws.append(["Date", "City", "Subzone", "Outlet", "Platform", "Stock-outs that day", "Dishes out", "Hours out", "Best sellers out", "Best sellers out (names)", "All dishes out (names)"])
    last_day = min(end, now.date())
    days = [start + timedelta(days=i) for i in range(max((last_day - start).days + 1, 0))]
    for key in sorted(groups, key=lambda k: (place[k][0].lower(), place[k][1].lower(), place[k][2].lower(), str(k[1]))):
        spans = [(aware(r.first_detected_at), aware(r.restored_at) if r.restored_at else now, r) for r in groups[key]]
        for d in days:
            a = datetime.combine(d, time.min, tzinfo=IST)
            b = a + timedelta(days=1)
            hit = [(max(s, a), min(e, b), r) for s, e, r in spans if s < b and e > a]
            names = {r.item_name for _, _, r in hit}
            bests = {r.item_name for _, _, r in hit if is_top(r)}
            dayws.append([d, place[key][0], place[key][1], place[key][2], str(key[1]).title(), len(hit), len(names),
                          round(sum((e - s).total_seconds() for s, e, _ in hit) / 3600, 1), len(bests),
                          "; ".join(sorted(bests))[:1500], "; ".join(sorted(names))[:1500]])
    for row in dayws.iter_rows(min_row=2, max_col=1):
        row[0].number_format = "dd mmm yyyy"

    for sheet in (*([best] if best else []), ws, dish, outlet, cityws, dayws):
        for row in sheet.iter_rows():
            if row[0].value in ("Measure", "Meal", "Platform", "Item", "Dish", "Outlet", "City", "Date"):
                for cell in row:
                    if cell.value is not None:
                        cell.font = Font(bold=True, color="FFFFFF")
                        cell.fill = PatternFill("solid", fgColor="0B1229")
                        cell.alignment = Alignment(vertical="center")
        sheet.freeze_panes = "A2"
        for i, col in enumerate(sheet.columns, 1):
            width = max((len(str(c.value)) for c in list(col)[:300] if c.value is not None), default=8)
            sheet.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 48)

    if best:  # one plain list to send to a client, without the other breakdowns
        for sheet in (ws, dish, outlet, cityws, dayws):
            wb.remove(sheet)
        best.auto_filter.ref = best.dimensions

    buf = BytesIO()
    wb.save(buf)
    name = f"stock-outs_{date.today().isoformat()}.xlsx"
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{name}"'
    return resp
