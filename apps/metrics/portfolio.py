"""Client portfolio: one row per client, one column per day, for the figures staff compare client to client.

Net sales, gross sales, orders, discounts and ads, added over every outlet of the client on Zomato and Swiggy (or on one of them, with ?platform=) (District dining is left out: its
figures would not compare). Week-to-date and month-to-date are worked out by the page from the same daily figures.

How each platform's own figures become comparable:
  * Zomato reports Sales (stored as gross_revenue) and its discount; net sales is that Sales minus the discount, as everywhere else
    on the site. The discount arrives about two days after the sales, so until then a recent day shows net = gross.
  * Swiggy reports Net Sales (stored as net_revenue) and its discount; gross sales is that Net Sales plus the discount.
Discounts are what the restaurant gave (Zomato's and Swiggy's own discount lines).
A day with no figures at all for a client comes back as null, not 0, so a gap in the collector is not read as a bad day.
"""

from datetime import date, timedelta

from django.db import connection
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.outlets.access import is_staff

METRICS = ["net_sales", "gross_sales", "orders", "ad_spend", "ad_sales", "discounts"]

_SQL = """
WITH od AS (
  SELECT b.client_id, md.outlet_id, md.platform, md.metric_date,
         SUM(md.value) FILTER (WHERE k.code = 'gross_revenue')   AS g,
         SUM(md.value) FILTER (WHERE k.code = 'net_revenue')     AS n,
         SUM(md.value) FILTER (WHERE k.code = 'discount_given')  AS d,
         SUM(md.value) FILTER (WHERE k.code = 'delivered_orders') AS o,
         SUM(md.value) FILTER (WHERE k.code = 'ad_spend')        AS asp,
         SUM(md.value) FILTER (WHERE k.code = 'ad_sales')        AS asl
  FROM metric_daily md
  JOIN kpis k ON k.id = md.kpi_id
  JOIN brand_outlets bo ON bo.id = md.outlet_id
  JOIN brands b ON b.id = bo.brand_id
  JOIN clients c ON c.id = b.client_id
  WHERE md.metric_date BETWEEN %(start)s AND %(end)s
    AND md.platform IN ('zomato', 'swiggy')
    AND (%(platform)s::text IS NULL OR md.platform = %(platform)s)
    AND k.code IN ('gross_revenue', 'net_revenue', 'discount_given', 'delivered_orders', 'ad_spend', 'ad_sales')
    AND NOT c.is_demo
  GROUP BY b.client_id, md.outlet_id, md.platform, md.metric_date
)
SELECT client_id, outlet_id, platform, metric_date,
  SUM(CASE platform WHEN 'zomato' THEN GREATEST(COALESCE(g, 0) - COALESCE(d, 0), 0) ELSE COALESCE(n, 0) END)
      FILTER (WHERE g IS NOT NULL OR n IS NOT NULL)                                         AS net_sales,
  SUM(CASE platform WHEN 'zomato' THEN COALESCE(g, 0) ELSE COALESCE(n, 0) + COALESCE(d, 0) END)
      FILTER (WHERE g IS NOT NULL OR n IS NOT NULL)                                         AS gross_sales,
  SUM(o) AS orders, SUM(asp) AS ad_spend, SUM(asl) AS ad_sales, SUM(d) AS discounts
FROM od
GROUP BY client_id, outlet_id, platform, metric_date
"""


def month_days(month: date) -> list[date]:
    nxt = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return [month + timedelta(days=i) for i in range((nxt - month).days)]


def read_params(request, today: date | None = None) -> tuple[date, date]:
    """(first day of the month, reference day) from ?month=YYYY-MM and ?date=YYYY-MM-DD.
    Default: the month of yesterday, with yesterday as the reference day (today's figures are not in yet)."""
    today = today or date.today()
    qp = request.query_params
    try:
        ref = date.fromisoformat(qp["date"]) if qp.get("date") else None
        month = date.fromisoformat(qp["month"] + "-01") if qp.get("month") else None
    except ValueError:
        raise ValidationError({"detail": "Use ?month=YYYY-MM and ?date=YYYY-MM-DD"})
    if ref is None:
        ref = today - timedelta(days=1)
        if month and (ref.year, ref.month) != (month.year, month.month):
            ref = month_days(month)[-1] if month < ref.replace(day=1) else month
    month = month or ref.replace(day=1)
    if month > today.replace(day=1):
        raise ValidationError({"detail": "That month has not started"})
    ref = min(ref, today)
    if (ref.year, ref.month) != (month.year, month.month):
        raise ValidationError({"detail": "The date must be inside the month"})
    return month, ref


def read_range(request, today: date | None = None):
    """(month, reference day, first day) from ?from=&to=, or None when no range was asked for. The month is the one the last day is in."""
    qp = request.query_params
    if not (qp.get("from") or qp.get("to")):
        return None
    today = today or date.today()
    try:
        start, end = date.fromisoformat(qp["from"]), date.fromisoformat(qp["to"])
    except (KeyError, ValueError):
        raise ValidationError({"detail": "Pick both dates: ?from=YYYY-MM-DD&to=YYYY-MM-DD"})
    if start > end:
        raise ValidationError({"detail": "The first date is after the last date"})
    if end > today:
        end = today
        start = min(start, end)
    if (end - start).days > 400:
        raise ValidationError({"detail": "Pick a range of at most 400 days"})
    return end.replace(day=1), end, start


def _add_series(many: list[dict], n: int) -> dict:
    """Several outlets' series added up; a day nobody has figures for stays empty."""
    out = {m: [None] * n for m in METRICS}
    for sr in many:
        for m in METRICS:
            for i, v in enumerate(sr[m]):
                if v is not None:
                    out[m][i] = round((out[m][i] or 0) + v, 2)
    return out


def _outlet(oid: int, o, series: dict) -> dict:
    """An outlet row: the full name, and its parts so the page and the Excel can show brand, city and subzone apart."""
    if o is None:
        return {"id": oid, "name": f"Outlet {oid}", "brand": "", "outlet": "", "area": "", "city": "", "zomato_id": "", "swiggy_id": "", "series": series}
    return {"id": oid, "name": o.display_name, "brand": o.brand.name, "outlet": (o.outlet_name or "").strip(), "area": (o.area or "").strip(),
            "city": (o.city or "").strip(), "zomato_id": o.zomato_id or "", "swiggy_id": o.swiggy_id or "", "series": series}


def build(month: date, ref: date, today: date | None = None, platform: str | None = None, split: bool = False, start: date | None = None) -> dict:
    """split=True also gives every outlet its figures per platform ("platforms"), for the Excel."""
    today = today or date.today()
    last = min(month_days(month)[-1], today)
    week_start = ref - timedelta(days=ref.weekday())  # weeks run Monday to Sunday
    # the month before is loaded whole too: the same weekday last week and the same date last month are compared with each day
    first = min((month - timedelta(days=1)).replace(day=1), week_start - timedelta(days=7), *([start] if start else []))
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    index = {d: i for i, d in enumerate(days)}
    shown_from = min(month, week_start, *([start] if start else []))  # a client with figures only before this (the earlier days are there for comparing) is not listed
    from apps.outlets.models import Client

    from apps.outlets.models import BrandOutlet

    names = dict(Client.objects.filter(is_demo=False).values_list("id", "name"))
    per_outlet: dict[int, dict[int, dict[str, list]]] = {}  # client -> outlet -> metric -> a value per day
    by_plat: dict[tuple, dict[str, list]] = {}  # (client, outlet, platform) -> metric -> a value per day, only with split
    with connection.cursor() as cur:
        cur.execute(_SQL, {"start": first, "end": last, "platform": platform})
        for client_id, outlet_id, plat, day, *values in cur.fetchall():
            if client_id not in names or day not in index:
                continue
            row = per_outlet.setdefault(client_id, {}).setdefault(outlet_id, {m: [None] * len(days) for m in METRICS})
            mine = by_plat.setdefault((client_id, outlet_id, plat), {m: [None] * len(days) for m in METRICS}) if split else None
            for metric, v in zip(METRICS, values):
                if v is not None:
                    row[metric][index[day]] = round((row[metric][index[day]] or 0) + float(v), 2)
                    if mine is not None:
                        mine[metric][index[day]] = round(float(v), 2)
    labels = {o.id: o for o in BrandOutlet.objects.filter(id__in={oid for c in per_outlet.values() for oid in c}).select_related("brand")}
    shown = lambda sr: any(v is not None for vals in sr.values() for v in vals[index[shown_from]:])
    clients = []
    for cid, outlets in per_outlet.items():
        total = {m: [None] * len(days) for m in METRICS}
        for sr in outlets.values():  # a client is its outlets added up; a day nobody has figures for stays empty
            for m in METRICS:
                for i, v in enumerate(sr[m]):
                    if v is not None:
                        total[m][i] = round((total[m][i] or 0) + v, 2)
        if not shown(total):
            continue
        listed = sorted((_outlet(oid, labels.get(oid), sr) for oid, sr in outlets.items() if shown(sr)), key=lambda o: o["name"].lower())
        plats = {}
        if split:
            for o in listed:
                o["platforms"] = {p: by_plat[(cid, o["id"], p)] for p in ("zomato", "swiggy") if (cid, o["id"], p) in by_plat}
            for p in ("zomato", "swiggy"):
                plats[p] = _add_series([o["platforms"][p] for o in listed if p in o["platforms"]], len(days))
        clients.append({"id": cid, "name": names[cid], "series": total, "outlets": listed, **({"platforms": plats} if split else {})})
    clients.sort(key=lambda c: c["name"].lower())
    return {"month": month.isoformat()[:7], "ref": ref.isoformat(), "days": [d.isoformat() for d in days],
            "month_from": index.get(month, 0), "range_from": index.get(start) if start else None, "week_from": index[week_start], "ref_index": index.get(ref),
            "metrics": METRICS, "platform": platform or "", "clients": clients}


@api_view(["GET"])
def portfolio(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only Compass staff can see the client portfolio.")
    picked = read_range(request)
    month, ref, start = picked if picked else (*read_params(request), None)
    platform = request.query_params.get("platform") or None
    if platform not in (None, "zomato", "swiggy"):
        raise ValidationError({"detail": "platform must be zomato or swiggy"})
    return Response(build(month, ref, platform=platform, start=start))


# the page's metrics, for the Excel: kind says how a figure is shown; num/den make a ratio of two other series
XLSX_METRICS = [
    ("net_sales", "Net sales", "inr", None), ("gross_sales", "Gross sales", "inr", None), ("orders", "Orders", "count", None),
    ("ad_spend", "Ad spend", "inr", None), ("ad_sales", "Ad sales", "inr", None), ("discounts", "Discounts", "inr", None),
    ("discount_pct", "Discount % of gross sales", "pct", ("discounts", "gross_sales")), ("roas", "Ad return", "x", ("ad_sales", "ad_spend")),
    ("ads_pct", "Ads % of net sales", "pct", ("ad_spend", "net_sales")),
]


def _range(series, key, ratio, kind, lo, hi):
    """(value, days with figures) over days lo..hi; a ratio is total over total."""
    def add(k):
        vals = [v for v in series[k][lo:hi + 1] if v is not None]
        return sum(vals), len(vals)
    if ratio:
        (a, an), (b, bn) = add(ratio[0]), add(ratio[1])
        return ((a / b) * (100 if kind == "pct" else 1) if b else None), min(an, bn)
    t, n = add(key)
    return (t if n else None), n


def figures(series, days, key, ratio, kind, ref_index, week_from, month_from):
    """The same figures the page shows for one row: the day, the same day last week and last month, week and month so far, and the changes."""
    def day(i):
        return None if i is None or i < 0 else _range(series, key, ratio, kind, i, i)[0]
    r = ref_index
    iso = lambda i: date.fromisoformat(days[i])
    back = days.index((iso(r) - timedelta(days=7)).isoformat()) if r is not None and (iso(r) - timedelta(days=7)).isoformat() in days else None
    prev_month = (iso(r).replace(day=1) - timedelta(days=1)) if r is not None else None
    mb = None
    if prev_month:
        target = prev_month.replace(day=min(iso(r).day, prev_month.day)).isoformat()
        mb = days.index(target) if target in days else None
    d_, lw, lm = day(r), day(back), day(mb)
    wtd = _range(series, key, ratio, kind, week_from, r) if r is not None else (None, 0)
    mtd = _range(series, key, ratio, kind, month_from, r) if r is not None else (None, 0)
    avg = lambda x: x[0] if ratio else (x[0] / x[1] if x[1] else None)
    delta = lambda a, b: None if a is None or not b else (a - b) / abs(b)
    return [d_, lw, delta(d_, lw), lm, delta(d_, lm), wtd[0], mtd[0], None if ratio else avg(wtd), None if ratio else avg(mtd),
            delta(d_, avg(wtd)), delta(d_, avg(mtd))]


@api_view(["GET"])
def portfolio_xlsx(request):
    """The portfolio page as Excel: one sheet per figure (net sales, gross sales, orders, ...), each with a row per client and, under it,
    a row per outlet, with the same columns as the page and a column for every day of the month."""
    from copy import copy
    from io import BytesIO

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    if not is_staff(request.user):
        raise PermissionDenied("Only Compass staff can see the client portfolio.")
    qp = request.query_params
    picked = read_range(request)  # a date range: the day columns run from..to, the comparisons are made on `to`
    month, ref, start = picked if picked else (*read_params(request), None)
    platform = qp.get("platform") or None
    if platform not in (None, "zomato", "swiggy"):
        raise ValidationError({"detail": "platform must be zomato or swiggy"})
    d = build(month, ref, platform=platform, split=True, start=start)
    days, r = d["days"], d["ref_index"]
    long = lambda iso: date.fromisoformat(iso).strftime("%a, %d %b")
    last_week = (date.fromisoformat(d["ref"]) - timedelta(days=7)).isoformat()
    prev = date.fromisoformat(d["ref"]).replace(day=1) - timedelta(days=1)
    last_month = prev.replace(day=min(date.fromisoformat(d["ref"]).day, prev.day)).isoformat()
    fmt = {"inr": "#,##0", "count": "#,##0", "pct": '0.0"%"', "x": '0.00"x"'}
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1229")
    side = Side(style="medium", color="0B1229")
    wb = Workbook()
    scratch = wb.active  # a sheet to make cell styles on, removed again before saving
    range_from = days.index(start.isoformat()) if start else None
    styles = {}

    def style(look, role, nf, last):
        """A cell style, made once and shared: setting fonts, fills and borders cell by cell is far too slow for a whole portfolio."""
        key = (look, role, nf, last)
        if key not in styles:
            c = scratch.cell(row=1, column=1)
            c.font = Font(bold=look in ("total", "total_g", "band"), color="475569" if look in ("zomato", "swiggy") else "0B1229")
            fill = {"band": "DCE6F5", "total_g": "EAF7EF", "zomato": "F8FAFC", "swiggy": "FFF8F1"}.get(look)
            c.fill = PatternFill("solid", fgColor=fill) if fill else PatternFill()
            c.border = Border(top=side if look == "band" else None, bottom=side if last else None)
            c.number_format = "General" if role == "text" or nf is None else "+0%;-0%;0%" if role == "pct" else nf
            styles[key] = copy(c._style)
        return styles[key]

    month_days_idx = list(range(range_from, r + 1)) if start else list(range(d["month_from"], len(days)))
    extra = ["Range total", "Range avg per day"] if start else []
    ncols = 8 + 11 + len(extra) + len(month_days_idx)
    for key, label, kind, ratio in XLSX_METRICS:
        ws = wb.create_sheet(label[:31])
        ws.append([f"{label}, " + (f"{long(start.isoformat())} to {long(ref.isoformat())}" if start else month.strftime("%B %Y")) + f", compared on {long(d['ref'])}" + (f" ({platform.title()} only)" if platform else " (Zomato and Swiggy)")])
        ws["A1"].font = Font(bold=True, size=13)
        ws.append([])
        ws.append(["Client", "Brand", "City", "Subzone", "Outlet", "Zomato ID", "Swiggy ID", "Platform", f"{long(d['ref'])} (the day)", f"{long(last_week)} (same day last week)", "Change vs last week",
                   f"{long(last_month)} (same date last month)", "Change vs last month", "WTD (week so far)", "MTD (month so far)",
                   "WTD avg per day", "MTD avg per day", "Day vs WTD avg", "Day vs MTD avg"] + extra + [long(days[i]) for i in month_days_idx])
        for c in ws[3]:
            c.font, c.fill = head_font, head_fill
        ws.freeze_panes = "I4"

        def put(client_name, parts, rows, bold=False):
            """One entity (the whole list, a client or an outlet) as a band naming the data point, then a Total row with its Zomato and Swiggy rows underneath."""
            ws.append([label] + [None] * (ncols - 1))  # the name sits in the first cell and reads across the empty ones next to it
            row = ws._current_row
            for col in range(1, ncols + 1):
                ws.cell(row=row, column=col)._style = style("band", "text", None, False)
            for n, (who, series) in enumerate(rows):
                f = figures(series, days, key, ratio, kind, r, d["week_from"], d["month_from"])
                per_day = [_range(series, key, ratio, kind, i, i)[0] for i in month_days_idx]
                span = _range(series, key, ratio, kind, range_from, r) if start else None
                more = [] if not start else [span[0], None if ratio else (span[0] / span[1] if span[1] else None)]
                ws.append([client_name, *parts, who, *f, *more, *per_day])
                last = n == len(rows) - 1
                look = ("total_g" if bold else "total") if who == "Total" else who.lower()
                row = ws._current_row
                for col in range(1, ncols + 1):
                    ws.cell(row=row, column=col)._style = style(look, "text" if col < 9 else "pct" if col in (11, 13, 18, 19) else "value", fmt[kind], last)

        def rows_of(total, plats):
            rows = [("Total", total)]
            if not platform:  # one platform picked: the total is that platform
                rows += [(p.title(), plats[p]) for p in ("zomato", "swiggy") if p in plats]
            return rows

        every = {p: _add_series([c["platforms"][p] for c in d["clients"] if p in c["platforms"]], len(days)) for p in ("zomato", "swiggy")}
        total = _add_series([c["series"] for c in d["clients"]], len(days))
        put(f"All clients ({len(d['clients'])})", ["", "", "", "", "", ""], rows_of(total, every), bold=True)
        for c in d["clients"]:
            put(c["name"], ["", "", "", "All outlets", "", ""], rows_of(c["series"], c["platforms"]), bold=True)
            for o in c["outlets"]:
                put(c["name"], [o["brand"], o["city"], o["area"], o["outlet"] or o["name"], o["zomato_id"], o["swiggy_id"]], rows_of(o["series"], o["platforms"]))
        for col, w in zip("ABCDEFGH", (28, 22, 16, 22, 28, 12, 12, 10)):
            ws.column_dimensions[col].width = w
        for i in range(9, 20 + len(extra) + len(month_days_idx)):
            ws.column_dimensions[get_column_letter(i)].width = 16 if i < 20 + len(extra) else 12
    wb.remove(scratch)
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="client-portfolio_{(start.isoformat() + "_to_") if start else ""}{d["ref"]}.xlsx"'
    return resp
