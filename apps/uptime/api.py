from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO
from zoneinfo import ZoneInfo

from django.db.models import Avg, F, Max, Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets.access import brands_for, get_brand, in_scope, outlet_ids
from apps.billing.access import require_module

from .models import OfflineEpisode, UptimeDaily, ZomatoOfflineHours
from apps.metrics.http_cache import cached_get

IST = ZoneInfo("Asia/Kolkata")


def _pct(online, checks):
    return round(online / checks * 100, 2) if checks else None


def _filtered(request, brand_id):
    """(episodes that overlap the period or are still going, uptime days in the period), limited to this login's outlets.
    An episode that started before the period but ended inside it counts too (offline Saturday night until Sunday night
    shows on Sunday)."""
    require_module(request.user, get_brand(request.user, brand_id), "store_uptime")
    qp = request.query_params
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    episodes = in_scope(OfflineEpisode.objects.filter(outlet__brand_id=brand_id), request.user).filter(
        Q(log_date__lte=end, restored_at__date__gte=start) | Q(log_date__range=(start, end)) | Q(is_active=True))
    days = in_scope(UptimeDaily.objects.filter(outlet__brand_id=brand_id, day__range=(start, end)), request.user)
    if outlet_ids(qp.get("outlet_id")):
        ids = outlet_ids(qp.get("outlet_id"))
        episodes, days = episodes.filter(outlet_id__in=ids), days.filter(outlet_id__in=ids)
    if qp.get("platform"):
        episodes, days = episodes.filter(platform_id=qp["platform"]), days.filter(platform_id=qp["platform"])
    return episodes, days, qp


@api_view(["GET"])
@cached_get(60)
def uptime_summary(request, brand_id):
    episodes, days, _ = _filtered(request, brand_id)
    totals = days.aggregate(checks=Sum("checks"), online=Sum("online_checks"), last=Max("updated_at"))
    ended = episodes.filter(is_active=False).aggregate(avg=Avg("downtime_minutes"))["avg"]
    fields = ("outlet_id", "outlet__outlet_name", "outlet__area", "outlet__city", "outlet__zomato_id")
    # the area tells stores apart: many have the brand as their name, and a few share an area, so the id goes along
    entry = lambda r: {"id": r["outlet_id"], "name": r["outlet__area"] or r["outlet__outlet_name"], "city": r["outlet__city"],
                       "zomato_id": r["outlet__zomato_id"], "zomato_hours": None, "zomato_days": {}, "uptime_pct": None, "checks": 0, "online": 0, "days": {}, "events": 0, "downtime_minutes": 0, "offline_since": None}
    by_outlet = {}
    for r in days.values(*fields).annotate(checks=Sum("checks"), online=Sum("online_checks")):
        by_outlet[r["outlet_id"]] = {**entry(r), "uptime_pct": _pct(r["online"], r["checks"]), "checks": r["checks"], "online": r["online"], "days": {}}
    for r in days.values("outlet_id", "day").annotate(checks=Sum("checks"), online=Sum("online_checks")):
        if r["outlet_id"] in by_outlet:
            by_outlet[r["outlet_id"]]["days"][r["day"].isoformat()] = _pct(r["online"], r["checks"])
    for r in episodes.values(*fields, "is_active", "first_detected_at", "downtime_minutes"):
        o = by_outlet.setdefault(r["outlet_id"], entry(r))
        o["events"] += 1
        o["downtime_minutes"] += r["downtime_minutes"]
        if r["is_active"]:
            o["offline_since"] = r["first_detected_at"]
    # Zomato's own offline hours per day (its owner-hub report): covers days our monitor wasn't running
    qp = request.query_params
    z_end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    z_start = date.fromisoformat(qp["start"]) if qp.get("start") else z_end - timedelta(days=29)
    zq = in_scope(ZomatoOfflineHours.objects.filter(outlet__brand_id=brand_id, day__range=(z_start, z_end)), request.user)
    if outlet_ids(qp.get("outlet_id")):
        zq = zq.filter(outlet_id__in=outlet_ids(qp.get("outlet_id")))
    for r in zq.values(*fields, "day", "hours"):
        o = by_outlet.setdefault(r["outlet_id"], entry(r))
        o["zomato_days"][r["day"].isoformat()] = float(r["hours"])
        o["zomato_hours"] = round((o["zomato_hours"] or 0) + float(r["hours"]), 2)
    outlets = sorted(by_outlet.values(), key=lambda o: (o["offline_since"] is None, o["uptime_pct"] is None, o["uptime_pct"] or 0, o["name"]))
    return Response({
        "uptime_pct": _pct(totals["online"] or 0, totals["checks"] or 0),
        "last_checked_at": totals["last"],
        "offline_now": episodes.filter(is_active=True).count(),
        "events": episodes.count(),
        "avg_downtime": round(ended) if ended is not None else None,
        "total_downtime": episodes.aggregate(n=Sum("downtime_minutes"))["n"] or 0,
        "trend": [{"date": r["day"], "value": _pct(r["online"], r["checks"])}
                  for r in days.values("day").annotate(checks=Sum("checks"), online=Sum("online_checks")).order_by("day")],
        "outlets": outlets,
    })


@api_view(["GET"])
def offline_episodes(request, brand_id):
    episodes, _, qp = _filtered(request, brand_id)
    if qp.get("status") == "active":
        episodes = episodes.filter(is_active=True)
    elif qp.get("status") == "restored":
        episodes = episodes.filter(is_active=False)
    offset, limit = int(qp.get("offset", 0)), min(int(qp.get("limit", 50)), 500)
    return Response([{"id": e.id, "outlet_id": e.outlet_id, "outlet_name": e.outlet.display_name, "zomato_id": e.outlet.zomato_id, "platform": e.platform_id,
                      "is_active": e.is_active, "first_detected_at": e.first_detected_at, "restored_at": e.restored_at,
                      "downtime_minutes": e.downtime_minutes}
                     for e in episodes.select_related("outlet__brand")[offset:offset + limit]])


@api_view(["GET"])
def uptime_changes(request):
    """Outlets offline right now, and those back online in the last 2 hours, across the brands this login can see
    (?brand_id= for one brand). Drives the corner popups."""
    brands = brands_for(request.user)
    if request.query_params.get("brand_id"):
        brands = brands.filter(pk=request.query_params["brand_id"])
    episodes = in_scope(OfflineEpisode.objects.filter(outlet__is_active=True, outlet__brand__in=brands), request.user)
    episodes = episodes.select_related("outlet__brand", "platform")
    row = lambda e: {"id": e.id, "outlet_id": e.outlet_id, "brand_id": e.outlet.brand_id, "brand": e.outlet.brand.name,
                     "outlet": e.outlet.area or e.outlet.outlet_name, "city": e.outlet.city, "platform": e.platform.name,
                     "since": e.first_detected_at, "restored_at": e.restored_at, "downtime_minutes": e.downtime_minutes}
    # an episode closed at its last offline check ended because the collector stopped: nobody saw the store come back
    back = (episodes.filter(is_active=False, restored_at__gte=timezone.now() - timedelta(hours=2))
            .exclude(restored_at=F("last_detected_at")).order_by("-restored_at")[:200])
    return Response({"offline": [row(e) for e in episodes.filter(is_active=True).order_by("-first_detected_at")[:200]],
                     "back": [row(e) for e in back]})


def _hm(minutes) -> str:
    m = int(minutes or 0)
    return f"{m // 60}h {m % 60}m" if m >= 60 else f"{m}m"


@api_view(["GET"])
def uptime_xlsx(request, brand_id):
    """The Store uptime page as Excel, for the period and filters it is showing: a summary (totals, by city, by outlet), the same day by day for
    every outlet, and every offline event. Nothing about what is offline right now: it is the history of the period."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from apps.outlets.models import BrandOutlet

    episodes, days_qs, qp = _filtered(request, brand_id)
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
    outlets_qs = in_scope(BrandOutlet.objects.filter(brand_id=brand_id, is_active=True, zomato__isnull=False), request.user, "id")
    if outlet_ids(qp.get("outlet_id")):
        outlets_qs = outlets_qs.filter(id__in=outlet_ids(qp.get("outlet_id")))
    outlets = {o.id: {"city": (o.city or "Unknown").strip(), "sub": (o.area or "").strip(), "name": o.display_name.split(" \u00b7 ", 1)[-1], "zid": o.zomato_id or ""}
               for o in outlets_qs}
    day_stats = defaultdict(lambda: {"checks": 0, "online": 0})
    for r in days_qs.values("outlet_id", "day").annotate(c=Sum("checks"), o=Sum("online_checks")):
        day_stats[(r["outlet_id"], r["day"])] = {"checks": r["c"] or 0, "online": r["o"] or 0}
    eps = list(episodes.filter(outlet_id__in=list(outlets)).order_by("first_detected_at")[:20000])
    started = defaultdict(lambda: [0, 0])  # (outlet, day) -> events that began that day, their downtime minutes
    per_outlet = defaultdict(lambda: {"events": 0, "minutes": 0, "longest": 0})
    for e in eps:
        o = per_outlet[e.outlet_id]
        o["events"] += 1
        o["minutes"] += e.downtime_minutes
        o["longest"] = max(o["longest"], e.downtime_minutes)
        if start <= e.log_date <= end:
            started[(e.outlet_id, e.log_date)][0] += 1
            started[(e.outlet_id, e.log_date)][1] += e.downtime_minutes
    zq = in_scope(ZomatoOfflineHours.objects.filter(outlet_id__in=list(outlets), day__range=(start, end)), request.user)
    zhours = {(r["outlet_id"], r["day"]): float(r["hours"]) for r in zq.values("outlet_id", "day", "hours")}

    stat = {}
    for oid in outlets:
        checks = sum(day_stats[(oid, d)]["checks"] for d in days)
        online = sum(day_stats[(oid, d)]["online"] for d in days)
        stat[oid] = {"checks": checks, "online": online, **per_outlet[oid], "zh": round(sum(zhours.get((oid, d), 0) for d in days), 1),
                     "zdays": sum(1 for d in days if (oid, d) in zhours)}
    pct = lambda n, d: (n / d) if d else None

    bold, grey = Font(bold=True), PatternFill("solid", fgColor="EEF2F7")
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"

    def add(sheet, row, style=None, fmt_pct=()):
        sheet.append(row)
        for i in fmt_pct:
            sheet.cell(row=sheet.max_row, column=i).number_format = "0.0%"
        for c in sheet[sheet.max_row]:
            if style == "head":
                c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1229")
            elif style == "total":
                c.font, c.fill = bold, grey

    def block(ids):
        return {"outlets": len(ids), "with_events": sum(1 for i in ids if stat[i]["events"]), "checks": sum(stat[i]["checks"] for i in ids),
                "online": sum(stat[i]["online"] for i in ids), "events": sum(stat[i]["events"] for i in ids), "minutes": sum(stat[i]["minutes"] for i in ids),
                "zh": round(sum(stat[i]["zh"] for i in ids), 1)}

    g = block(list(outlets))
    ws.append([f"Store uptime and offline hours, {start.isoformat()} to {end.isoformat()}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    add(ws, ["Monitored outlets", "Outlets that went offline", "Uptime %", "Offline events", "Total downtime", "Avg downtime per event", "Zomato's own offline hours"], "head")
    add(ws, [g["outlets"], g["with_events"], pct(g["online"], g["checks"]), g["events"], _hm(g["minutes"]),
             _hm(g["minutes"] / g["events"]) if g["events"] else "\u2014", g["zh"]], "total", fmt_pct=(3,))
    ws.append([])
    ws.append(["How to read: uptime % is the share of our live checks (every 5 minutes, during opening hours) that found the store online. Downtime counts only the minutes the "
               "store was meant to be open. Zomato's own offline hours is the figure from Zomato's partner dashboard; it covers days our monitor wasn't running."])
    ws.append([])
    by_city = defaultdict(list)
    for oid, o in outlets.items():
        by_city[o["city"]].append(oid)
    ws.append(["City breakdown"])
    ws[f"A{ws.max_row}"].font = Font(bold=True, size=12)
    head = ["City", "Monitored outlets", "Outlets that went offline", "Uptime %", "Offline events", "Total downtime", "Avg downtime per event", "Zomato's own offline hours"]
    add(ws, head, "head")
    for city in sorted(by_city):
        c = block(by_city[city])
        add(ws, [city, c["outlets"], c["with_events"], pct(c["online"], c["checks"]), c["events"], _hm(c["minutes"]),
                 _hm(c["minutes"] / c["events"]) if c["events"] else "\u2014", c["zh"]], fmt_pct=(4,))
    add(ws, ["All outlets", g["outlets"], g["with_events"], pct(g["online"], g["checks"]), g["events"], _hm(g["minutes"]),
             _hm(g["minutes"] / g["events"]) if g["events"] else "\u2014", g["zh"]], "total", fmt_pct=(4,))
    ws.append([])
    ws.append(["Outlet breakdown"])
    ws[f"A{ws.max_row}"].font = Font(bold=True, size=12)
    add(ws, ["City", "Subzone", "Outlet", "Zomato ID", "Uptime %", "Checks", "Offline events", "Total downtime", "Avg downtime per event", "Longest offline",
             "Zomato's own offline hours", "Days with a Zomato figure"], "head")
    for city in sorted(by_city):
        for oid in sorted(by_city[city], key=lambda i: (outlets[i]["sub"].lower(), outlets[i]["name"].lower(), i)):
            o, x = outlets[oid], stat[oid]
            add(ws, [city, o["sub"], o["name"], o["zid"], pct(x["online"], x["checks"]), x["checks"], x["events"], _hm(x["minutes"]),
                     _hm(x["minutes"] / x["events"]) if x["events"] else "\u2014", _hm(x["longest"]) if x["events"] else "\u2014", x["zh"], x["zdays"]], fmt_pct=(5,))

    dw = wb.create_sheet("Day wise")
    dw.append(["Date", "City", "Subzone", "Outlet", "Zomato ID", "Uptime % (our checks)", "Checks", "Offline events that started", "Downtime of those events", "Zomato's own offline hours"])
    for oid in sorted(outlets, key=lambda i: (outlets[i]["city"].lower(), outlets[i]["sub"].lower(), outlets[i]["name"].lower(), i)):
        o = outlets[oid]
        for d in days:
            ds, ev = day_stats.get((oid, d)), started.get((oid, d))
            dw.append([d, o["city"], o["sub"], o["name"], o["zid"], pct(ds["online"], ds["checks"]) if ds and ds["checks"] else None, ds["checks"] if ds else 0,
                       ev[0] if ev else 0, _hm(ev[1]) if ev else "", zhours.get((oid, d))])
            dw.cell(row=dw.max_row, column=1).number_format = "dd mmm yyyy"
            dw.cell(row=dw.max_row, column=6).number_format = "0.0%"

    evs = wb.create_sheet("Offline events")
    evs.append(["City", "Subzone", "Outlet", "Zomato ID", "Went offline", "Back online", "Status", "Downtime (open hours)", "Downtime (minutes)"])
    for e in sorted(eps, key=lambda e: (outlets[e.outlet_id]["city"].lower(), outlets[e.outlet_id]["sub"].lower(), e.first_detected_at)):
        o = outlets[e.outlet_id]
        ts = lambda t: t.astimezone(IST).strftime("%Y-%m-%d %H:%M") if t else ""
        evs.append([o["city"], o["sub"], o["name"], o["zid"], ts(e.first_detected_at), ts(e.restored_at) if e.restored_at else "\u2014",
                    "Offline" if e.is_active else "Back online", _hm(e.downtime_minutes), e.downtime_minutes])

    for sheet in wb.worksheets:
        if sheet.title == "Summary":
            for i, w in enumerate((16, 18, 26, 14, 14, 16, 16, 18, 18, 16, 16, 16), 1):
                sheet.column_dimensions[get_column_letter(i)].width = w
            for row in sheet.iter_rows():
                for c in row:
                    if c.value is not None:
                        c.alignment = Alignment(wrap_text=True, vertical="top")
            continue
        for c in sheet[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1229")
        sheet.freeze_panes = "A2"
        for i, col in enumerate(sheet.columns, 1):
            width = max((len(str(c.value)) for c in list(col)[:300] if c.value is not None), default=8)
            sheet.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 40)
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="store-uptime_{start.isoformat()}_to_{end.isoformat()}.xlsx"'
    return resp
