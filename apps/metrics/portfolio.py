"""Client portfolio: one row per client, one column per day, for the figures staff compare client to client.

Net sales, gross sales, orders, discounts and ads, added over every outlet of the client on Zomato and Swiggy (or on one of them, with ?platform=) (District dining is left out: its
figures would not compare). Week-to-date and month-to-date are worked out by the page from the same daily figures.

How each platform's own figures become comparable:
  * Zomato reports Sales (stored as gross_revenue) and its discount. That Sales is already after the discount (checked against its
    order totals on 2026-12-22), so it is the net sales; gross sales is that Sales plus the discount.
  * Swiggy reports Net Sales (stored as net_revenue) and its discount; gross sales is that Net Sales plus the discount.
  The discount arrives about two days after the sales, so until then a recent day shows gross = net.
Discounts are what the restaurant gave (Zomato's and Swiggy's own discount lines).
A day with no figures at all for a client comes back as null, not 0, so a gap in the collector is not read as a bad day.

?side=dining is the same sheet for Zomato District dine-in sales, bill by bill from the report Zomato emails (collector zomato.dining_payouts):
gross sales is the bill, discounts Zomato's instant discount, net sales the one less the other, on the day the bill was paid; a refund takes its
amount off, and neither refunds nor forfeited booking amounts count as a bill. Only days the report was read for (dining_report_reads) have
figures: a read day without bills is 0, any other day is null. _read / _of in a series say how many of its outlets each day was read for.
"""

from datetime import date, timedelta

from django.db import connection
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.outlets.access import is_staff

METRICS = ["net_sales", "gross_sales", "orders", "ad_spend", "ad_sales", "discounts"]
LATE = ("ad_spend", "ad_sales", "discounts")  # reach us later than the sales
AD_GST = 1.18  # the apps report ad spend before GST; the statements charge it with 18% (Zomato checked against its statements on 2026-12-28)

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
  SUM(CASE platform WHEN 'zomato' THEN COALESCE(g, 0) ELSE COALESCE(n, 0) END)
      FILTER (WHERE g IS NOT NULL OR n IS NOT NULL)                                         AS net_sales,
  SUM(CASE platform WHEN 'zomato' THEN COALESCE(g, 0) ELSE COALESCE(n, 0) END + COALESCE(d, 0))
      FILTER (WHERE g IS NOT NULL OR n IS NOT NULL)                                         AS gross_sales,
  SUM(o) AS orders, SUM(asp) AS ad_spend, SUM(asl) AS ad_sales, SUM(d) AS discounts
FROM od
GROUP BY client_id, outlet_id, platform, metric_date
"""


DINING_METRICS = ["net_sales", "gross_sales", "bills", "discounts"]

_DINING_SQL = """
WITH t AS (
  SELECT res_id, (occurred_at AT TIME ZONE 'Asia/Kolkata')::date AS day, SUM(bill_amount) AS gross, SUM(COALESCE(instant_discount, 0)) AS disc,
         COUNT(*) FILTER (WHERE lower(kind) <> 'refund' AND lower(transaction_type) <> 'forfeited amount') AS bills
  FROM dining_payout_transactions
  WHERE occurred_at >= (%(start)s::date - 1) AND occurred_at < (%(end)s::date + 2)
  GROUP BY 1, 2
)
SELECT b.client_id, bo.id, 'district', r.day,
       COALESCE(t.gross - t.disc, 0), COALESCE(t.gross, 0), COALESCE(t.bills, 0), COALESCE(t.disc, 0)
FROM dining_report_reads r
JOIN brand_outlets bo ON bo.zomato_res_id = r.res_id
JOIN brands b ON b.id = bo.brand_id
JOIN clients c ON c.id = b.client_id
LEFT JOIN t ON t.res_id = r.res_id AND t.day = r.day
WHERE r.day BETWEEN %(start)s AND %(end)s AND NOT c.is_demo
"""


def dining_outlets():
    """The active outlets marked as dining, of real clients: the ones the report is asked for."""
    from apps.outlets.models import BrandOutlet

    return BrandOutlet.objects.filter(is_active=True, zomato__is_active=True, zomato__is_dining=True, brand__client__is_demo=False)


# the online % each platform reports for an outlet and day (an average, so it is carried as a sum and a count and averaged over whatever is picked)
_ONLINE_SQL = """
SELECT md.outlet_id, md.platform, md.metric_date, md.value
FROM metric_daily md
JOIN kpis k ON k.id = md.kpi_id
JOIN brand_outlets bo ON bo.id = md.outlet_id
JOIN brands b ON b.id = bo.brand_id
JOIN clients c ON c.id = b.client_id
WHERE k.code = 'online_pct' AND md.platform IN ('zomato', 'swiggy') AND md.metric_date BETWEEN %(start)s AND %(end)s
  AND (%(platform)s::text IS NULL OR md.platform = %(platform)s) AND NOT c.is_demo
"""


def _online_block(zomato: list, swiggy: list, n: int) -> dict:
    """{"zomato": {"s": sum per day, "n": count per day}, "swiggy": ..., "total": both together}, from lists of per-day values (None where there is none)."""
    def add(lists):
        s, c = [0.0] * n, [0] * n
        for arr in lists:
            for i, v in enumerate(arr or ()):
                if v is not None:
                    s[i] += v
                    c[i] += 1
        return {"s": [round(x, 1) for x in s], "n": c}
    return {"zomato": add(zomato), "swiggy": add(swiggy), "total": add(zomato + swiggy)}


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


def _add_series(many: list[dict], n: int, metrics: list[str] = METRICS) -> dict:
    """Several outlets' series added up; a day nobody has figures for stays empty."""
    out = {m: [None] * n for m in metrics}
    for sr in many:
        for m in metrics:
            for i, v in enumerate(sr[m]):
                if v is not None:
                    out[m][i] = round((out[m][i] or 0) + v, 2)
    if many and "_read" in many[0]:
        out["_read"], out["_of"] = [sum(sr["_read"][i] for sr in many) for i in range(n)], sum(sr["_of"] for sr in many)
    return out


def _outlet(oid: int, o, series: dict) -> dict:
    """An outlet row: the full name, and its parts so the page and the Excel can show brand, city and subzone apart."""
    if o is None:
        return {"id": oid, "name": f"Outlet {oid}", "brand": "", "outlet": "", "area": "", "city": "", "zomato_id": "", "swiggy_id": "", "series": series}
    return {"id": oid, "name": o.display_name, "brand": o.brand.name, "outlet": (o.outlet_name or "").strip(), "area": (o.area or "").strip(),
            "city": (o.city or "").strip(), "zomato_id": o.zomato_id or "", "swiggy_id": o.swiggy_id or "", "series": series}


def read_filter(request) -> set[int] | None:
    """The outlets picked with ?brands=1,2 (every outlet of those brands) and ?outlets=5,6, added together; None when nothing is picked (everything).
    ?team= keeps only the clients of one of our teams ("none": clients not given to a team yet), also out of the picked ones."""
    from apps.outlets.models import BrandOutlet, Client

    def ids(name):
        out = set()
        for part in str(request.query_params.get(name) or "").split(","):
            if part.strip():
                if not part.strip().isdigit():
                    raise ValidationError({"detail": f"{name} must be numbers separated by commas"})
                out.add(int(part))
        return out

    brands, outlets = ids("brands"), ids("outlets")
    team = request.query_params.get("team") or ""
    if team and team != "none" and team not in dict(Client.TEAMS):
        raise ValidationError({"detail": "Unknown team"})
    if not brands and not outlets and not team:
        return None
    qs = BrandOutlet.objects.all()
    if brands or outlets:
        qs = qs.filter(models_q(brands, outlets))
    if team:
        qs = qs.filter(brand__client__team="" if team == "none" else team)
    return set(qs.values_list("id", flat=True))


def models_q(brands: set, outlets: set):
    from django.db.models import Q

    return Q(brand_id__in=brands) | Q(id__in=outlets)


def options(dining: bool = False) -> list[dict]:
    """What the page's brand and outlet picker offers: every active outlet of every real client, as client > brand > outlets."""
    from apps.outlets.models import BrandOutlet

    tree: dict = {}
    rows = (dining_outlets() if dining else BrandOutlet.objects.filter(is_active=True, brand__client__is_demo=False)).select_related("brand__client").order_by("brand__client__name", "brand__name", "city", "area", "outlet_name")
    for o in rows:
        c = tree.setdefault(o.brand.client_id, {"id": o.brand.client_id, "name": o.brand.client.name, "team": o.brand.client.team, "brands": {}})
        b = c["brands"].setdefault(o.brand_id, {"id": o.brand_id, "name": o.brand.name, "outlets": []})
        b["outlets"].append({"id": o.id, "name": ", ".join(x for x in ((o.area or o.outlet_name or "").strip(), (o.city or "").strip()) if x) or f"Outlet {o.id}"})
    return [{**c, "brands": list(c["brands"].values())} for c in tree.values()]


def build(month: date, ref: date, today: date | None = None, platform: str | None = None, split: bool = False, start: date | None = None,
          only: set[int] | None = None, dining: bool = False) -> dict:
    """split=True also gives every outlet its figures per platform ("platforms"), for the Excel. only: just these outlets (None = all).
    dining=True: dine-in sales instead of delivery."""
    today = today or date.today()
    metrics = DINING_METRICS if dining else METRICS
    last = min(month_days(month)[-1], today)
    week_start = ref - timedelta(days=ref.weekday())  # weeks run Monday to Sunday
    # the month before is loaded whole too: the same weekday last week and the same date last month are compared with each day
    first = min((month - timedelta(days=1)).replace(day=1), week_start - timedelta(days=7), *([start] if start else []),
                *([start - (ref - start) - timedelta(days=1)] if start and split else []))  # side by side sets a picked stretch against the one just before it
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    index = {d: i for i, d in enumerate(days)}
    shown_from = min(month, week_start, *([start] if start else []))  # a client with figures only before this (the earlier days are there for comparing) is not listed
    from apps.outlets.models import Client

    from apps.outlets.models import BrandOutlet

    names = dict(Client.objects.filter(is_demo=False).values_list("id", "name"))
    per_outlet: dict[int, dict[int, dict[str, list]]] = {}  # client -> outlet -> metric -> a value per day
    by_plat: dict[tuple, dict[str, list]] = {}  # (client, outlet, platform) -> metric -> a value per day, only with split
    came: dict[tuple, list[int]] = {}  # (platform, metric) -> how many outlets have it, per day, over every client
    with connection.cursor() as cur:
        cur.execute(_DINING_SQL, {"start": first, "end": last}) if dining else cur.execute(_SQL, {"start": first, "end": last, "platform": platform})
        for client_id, outlet_id, plat, day, *values in cur.fetchall():
            if client_id not in names or day not in index:
                continue
            if split:
                for metric, v in zip(metrics, values):
                    if v is not None and metric in LATE:
                        came.setdefault((plat, metric), [0] * len(days))[index[day]] += 1
            if only is not None and outlet_id not in only:
                continue
            row = per_outlet.setdefault(client_id, {}).setdefault(outlet_id, {m: [None] * len(days) for m in metrics})
            mine = by_plat.setdefault((client_id, outlet_id, plat), {m: [None] * len(days) for m in METRICS}) if split else None
            for metric, v in zip(metrics, values):
                if v is not None:
                    row[metric][index[day]] = round((row[metric][index[day]] or 0) + float(v), 2)
                    if mine is not None:
                        mine[metric][index[day]] = round(float(v), 2)
    online: dict[tuple, list] = {}  # (outlet, platform) -> online % per day
    if split:
        with connection.cursor() as cur:
            cur.execute(_ONLINE_SQL, {"start": first, "end": last, "platform": platform})
            for outlet_id, plat, day, value in cur.fetchall():
                if day in index and value is not None and (only is None or outlet_id in only):
                    online.setdefault((outlet_id, plat), [None] * len(days))[index[day]] = float(value)
    labels = {o.id: o for o in BrandOutlet.objects.filter(id__in={oid for c in per_outlet.values() for oid in c}).select_related("brand")}
    shown = lambda sr: any(v is not None for m in metrics for v in sr[m][index[shown_from]:])
    if dining:
        for outlets in per_outlet.values():
            for sr in outlets.values():
                sr["_read"], sr["_of"] = [int(v is not None) for v in sr["net_sales"]], 1
    clients = []
    for cid, outlets in per_outlet.items():
        total = _add_series(list(outlets.values()), len(days), metrics)  # a client is its outlets added up
        if not shown(total):
            continue
        listed = sorted((_outlet(oid, labels.get(oid), sr) for oid, sr in outlets.items() if shown(sr)), key=lambda o: o["name"].lower())
        plats = {}
        if split:
            for o in listed:
                o["platforms"] = {p: by_plat[(cid, o["id"], p)] for p in ("zomato", "swiggy") if (cid, o["id"], p) in by_plat}
            for p in ("zomato", "swiggy"):
                plats[p] = _add_series([o["platforms"][p] for o in listed if p in o["platforms"]], len(days))
            for o in listed:
                o["online"] = _online_block([online.get((o["id"], "zomato"))], [online.get((o["id"], "swiggy"))], len(days))
            client_online = _online_block([online.get((o["id"], "zomato")) for o in listed], [online.get((o["id"], "swiggy")) for o in listed], len(days))
        clients.append({"id": cid, "name": names[cid], "series": total, "outlets": listed, **({"platforms": plats, "online": client_online} if split else {})})
    clients.sort(key=lambda c: c["name"].lower())
    return {"month": month.isoformat()[:7], "ref": ref.isoformat(), "days": [d.isoformat() for d in days],
            "month_from": index.get(month, 0), "range_from": index.get(start) if start else None, "week_from": index[week_start], "ref_index": index.get(ref),
            "metrics": metrics, "platform": platform or "", "clients": clients, **({"in_till": _in_till(came)} if split else {}), **({"unread": _unread(clients, only)} if dining else {})}


def _in_till(came: dict) -> dict:
    """{platform: {metric: index of the last day whose figures are in}}: a day fewer than half as many outlets have as the best day is still coming in."""
    out = {p: {m: -1 for m in LATE} for p in ("zomato", "swiggy")}
    for (p, m), n in came.items():
        out[p][m] = max(i for i, c in enumerate(n) if 2 * c >= max(n))
    return out


def _unread(clients: list[dict], only: set[int] | None) -> list[dict]:
    """The dining outlets with no day read in what is shown: they are missing from the totals, so the page names them."""
    have = {o["id"] for c in clients for o in c["outlets"]}
    rows = dining_outlets().exclude(id__in=have).select_related("brand__client").order_by("brand__client__name", "outlet_name", "id")
    return [{"client": o.brand.client.name, "name": o.display_name, "res_id": o.zomato_id or ""} for o in rows if only is None or o.id in only]


def read_side(request) -> bool:
    """True for ?side=dining."""
    side = request.query_params.get("side") or ""
    if side not in ("", "dining"):
        raise ValidationError({"detail": "side must be dining, or left out"})
    return side == "dining"


@api_view(["GET"])
def portfolio(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only Compass staff can see the client portfolio.")
    picked = read_range(request)
    month, ref, start = picked if picked else (*read_params(request), None)
    platform = request.query_params.get("platform") or None
    if platform not in (None, "zomato", "swiggy"):
        raise ValidationError({"detail": "platform must be zomato or swiggy"})
    only, dining = read_filter(request), read_side(request)
    return Response({**build(month, ref, platform=platform, start=start, split=not dining and request.query_params.get("split") == "1", only=only, dining=dining), "options": options(dining),
                     "filtered": only is not None})


# the page's metrics, for the Excel: kind says how a figure is shown; num/den make a ratio of two other series
XLSX_METRICS = [
    ("net_sales", "Net sales", "inr", None), ("gross_sales", "Gross sales", "inr", None), ("orders", "Orders", "count", None),
    ("ad_spend", "Ad spend", "inr", None), ("ad_spend_gst", "Ad spend with 18% GST", "inr", None), ("ad_sales", "Ad sales", "inr", None), ("discounts", "Discounts", "inr", None),
    ("discount_pct", "Discount % of gross sales", "pct", ("discounts", "gross_sales")), ("roas", "Ad return", "x", ("ad_sales", "ad_spend")),
    ("ads_pct", "Ads % of net sales", "pct", ("ad_spend", "net_sales")),
]

DINING_XLSX = [
    ("net_sales", "Net sales", "inr", None), ("gross_sales", "Gross sales", "inr", None), ("bills", "Bills", "count", None),
    ("avg_bill", "Average bill", "inr", ("gross_sales", "bills")), ("discounts", "Discounts", "inr", None),
    ("discount_pct", "Discount % of gross sales", "pct", ("discounts", "gross_sales")),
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


def _span(series, key, ratio, kind, lo, hi):
    """_range for comparing two stretches: where a series knows how many of its outlets were read, a day read for half of them is half a day."""
    value, n = _range(series, key, ratio, kind, lo, hi)
    return value, sum(series["_read"][lo:hi + 1]) / series["_of"] if series.get("_of") else n


def span_change(now, days, before, days_before):
    """The change between two stretches, each (value, days with figures). None when one side misses many more days than the other, as it would
    compare unlike with like (the page's pfSpanChange is the same rule)."""
    (a, n), (b, n_before) = now, before
    if a is None or not b or abs((days - n) - (days_before - n_before)) > 0.1 * max(days, days_before):
        return None
    return (a - b) / abs(b)


def figures(series, days, key, ratio, kind, ref_index, week_from, month_from):
    """The same figures the page shows for one row: the day, the same day last week and last month, the week and month so far
    against the same days last week and the same dates last month, and the changes."""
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
    lwtd = lmtd = (None, 0)
    wow = mom = None
    if r is not None:
        if week_from >= 7:
            lwtd = _range(series, key, ratio, kind, week_from - 7, r - 7)
            wow = span_change(_span(series, key, ratio, kind, week_from, r), r - week_from + 1, _span(series, key, ratio, kind, week_from - 7, r - 7), r - week_from + 1)
        first = (iso(r).replace(day=1) - timedelta(days=1)).replace(day=1).isoformat()
        if mb is not None and first in days:
            lo = days.index(first)
            lmtd = _range(series, key, ratio, kind, lo, mb)
            mom = span_change(_span(series, key, ratio, kind, month_from, r), r - month_from + 1, _span(series, key, ratio, kind, lo, mb), mb - lo + 1)
    avg = lambda x: x[0] if ratio else (x[0] / x[1] if x[1] else None)
    delta = lambda a, b: None if a is None or not b else (a - b) / abs(b)
    return [d_, lw, delta(d_, lw), lm, delta(d_, lm), wtd[0], lwtd[0], wow, mtd[0], lmtd[0], mom, None if ratio else avg(wtd), None if ratio else avg(mtd),
            delta(d_, avg(wtd)), delta(d_, avg(mtd))]


def weeks_of(d, start=None, today=None) -> list[tuple[int, int]]:
    """(first, last) day index of every week, Monday to Sunday, that touches the month (or the picked range from day index `start`);
    the week still running ends on the last day with sales before today, which is not over (the page's pfWeeks is the same)."""
    days = d["days"]
    if start is not None:
        end = d["ref_index"]
    else:
        upto = (today or date.today()).isoformat()
        end = max((i for c in d["clients"] for i in range(len(days)) if days[i] < upto and c["series"]["net_sales"][i] is not None), default=-1)
    first = date.fromisoformat(days[d["month_from"] if start is None else start])
    lo = (first - timedelta(days=first.weekday()) - date.fromisoformat(days[0])).days
    return [(i, min(i + 6, end)) for i in range(lo, end + 1, 7) if i >= 0] if end is not None else []


@api_view(["GET"])
def portfolio_xlsx(request):
    """The portfolio page as Excel: one sheet per figure (net sales, gross sales, orders, ...), each with a row per client and, under it,
    a row per outlet and platform (each with its own res ID), with the same columns as the page and a column for every day."""
    from copy import copy
    from io import BytesIO

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    if not is_staff(request.user):
        raise PermissionDenied("Only Compass staff can see the client portfolio.")
    qp = request.query_params
    picked = read_range(request)  # a date range: the day columns run from..to, the comparisons are made on `to`
    month, ref, start = picked if picked else (*read_params(request), None)
    platform = qp.get("platform") or None
    if platform not in (None, "zomato", "swiggy"):
        raise ValidationError({"detail": "platform must be zomato or swiggy"})
    dining = read_side(request)
    d = build(month, ref, platform=platform, split=not dining, start=start, only=read_filter(request), dining=dining)
    days, r = d["days"], d["ref_index"]
    long = lambda iso: date.fromisoformat(iso).strftime("%a, %d %b")
    last_week = (date.fromisoformat(d["ref"]) - timedelta(days=7)).isoformat()
    prev = date.fromisoformat(d["ref"]).replace(day=1) - timedelta(days=1)
    last_month = prev.replace(day=min(date.fromisoformat(d["ref"]).day, prev.day)).isoformat()
    fmt = {"inr": "#,##0", "count": "#,##0", "pct": '0.0"%"', "x": '0.00"x"'}
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0B1229")
    wb = Workbook()
    scratch = wb.active  # a sheet to make cell styles on, removed again before saving
    range_from = days.index(start.isoformat()) if start else None
    styles = {}

    def style(look, role, nf):
        """A cell style, made once and shared: setting fonts and fills cell by cell is far too slow for a whole portfolio."""
        key = (look, role, nf)
        if key not in styles:
            c = scratch.cell(row=1, column=1)
            c.font = Font(bold=look == "client")
            c.fill = PatternFill("solid", fgColor="EAF7EF") if look == "client" else PatternFill()
            c.number_format = "General" if role == "text" else "+0%;-0%;0%" if role == "pct" else nf
            styles[key] = copy(c._style)
        return styles[key]

    month_days_idx = list(range(range_from, r + 1)) if start else list(range(d["month_from"], len(days)))
    # every figure comes as Total, Zomato and Swiggy side by side (just one column when a single platform was picked)
    who = ["Total"] if platform or dining else ["Total", "Zomato", "Swiggy"]
    n = len(who)
    figure_labels = [f"{long(d['ref'])} (the day)", f"{long(last_week)} (same day last week)", "Change vs last week", f"{long(last_month)} (same date last month)",
                     "Change vs last month", "WTD (week so far)", "Last week, same days", "Week on week",
                     "MTD (month so far)", "Last month, same dates", "Month on month", "WTD avg per day", "MTD avg per day", "Day vs WTD avg", "Day vs MTD avg"]
    weeks = weeks_of(d, range_from)
    short = lambda i: f"{date.fromisoformat(days[i]).day} {date.fromisoformat(days[i]):%b}"
    figure_labels += [x for a, b in weeks for x in (f"Week {short(a)} - {short(b)}", "Change vs week before" if b == a + 6 else "Change vs same days, week before")]
    group_labels = figure_labels + (["Range total", "Range avg per day"] if start else []) + [long(days[i]) for i in month_days_idx]
    pct_groups = {2, 4, 7, 10, 13, 14} | {16 + 2 * i for i in range(len(weeks))}  # the figures that are a change, shown as a percentage
    ncols = 7 + n * len(group_labels)
    head_fills = {"Total": "0B1229", "Zomato": "C2273A", "Swiggy": "E07312"}
    empty = {m: [None] * len(days) for m in METRICS}
    for key, label, kind, ratio in DINING_XLSX if dining else XLSX_METRICS:
        ws = wb.create_sheet(label[:31])
        ws.append(["Client", "Brand", "City", "Subzone", "Outlet", "Zomato ID", "Swiggy ID"] + [f"{g} · {w}" if n > 1 else g for g in group_labels for w in who])
        for col, c in enumerate(ws[1], 1):
            c.font = head_font
            c.fill = PatternFill("solid", fgColor=head_fills[who[(col - 8) % n]] if col > 7 else "0B1229")
        ws.freeze_panes = "H2"

        def values(series):
            if key == "ad_spend_gst":
                series = {**series, key: [None if v is None else v * AD_GST for v in series["ad_spend"]]}
            f = figures(series, days, key, ratio, kind, r, d["week_from"], d["month_from"])
            span = _range(series, key, ratio, kind, range_from, r) if start else None
            more = [] if not start else [span[0], None if ratio else (span[0] / span[1] if span[1] else None)]
            by_week = []
            for a, b in weeks:
                now = _span(series, key, ratio, kind, a, b)
                by_week += [now[0], span_change(now, b - a + 1, _span(series, key, ratio, kind, a - 7, b - 7), b - a + 1) if a >= 7 else None]
            return f + by_week + more + [_range(series, key, ratio, kind, i, i)[0] for i in month_days_idx]

        def put(identity, total, plats, look):
            """One row: who it is, then each figure as Total, Zomato and Swiggy next to each other."""
            sides = [values(total)] + ([values(plats.get("zomato") or empty), values(plats.get("swiggy") or empty)] if n > 1 else [])
            ws.append([*identity, *[v for group in zip(*sides) for v in group]])
            row = ws._current_row
            for col in range(1, ncols + 1):
                g = (col - 8) // n
                ws.cell(row=row, column=col)._style = style(look, "text" if col < 8 else "pct" if g in pct_groups else "value", fmt[kind])

        every = _add_series([c["series"] for c in d["clients"]], len(days), d["metrics"])
        every_p = {} if dining else {p: _add_series([c["platforms"][p] for c in d["clients"] if p in c["platforms"]], len(days)) for p in ("zomato", "swiggy")}
        put([f"All clients ({len(d['clients'])})", "", "", "", "", "", ""], every, every_p, "client")
        for c in d["clients"]:
            put([c["name"], "", "", "", "All outlets", "", ""], c["series"], c.get("platforms"), "client")
            for o in c["outlets"]:
                put([c["name"], o["brand"], o["city"], o["area"], o["outlet"] or o["name"], o["zomato_id"], o["swiggy_id"]], o["series"], o.get("platforms"), "outlet")
        for col, w in zip("ABCDEFG", (28, 22, 16, 22, 28, 12, 12)):
            ws.column_dimensions[col].width = w
        for i in range(8, ncols + 1):
            ws.column_dimensions[get_column_letter(i)].width = 14 if (i - 8) // n < len(figure_labels) else 11
    if dining and d["unread"]:
        ws = wb.create_sheet("Not read")
        ws.append(["Client", "Outlet", "Zomato ID", "These dining outlets have no sales read for these dates and are not in the totals"])
        for o in d["unread"]:
            ws.append([o["client"], o["name"], o["res_id"]])
        for col, w in zip("ABCD", (28, 40, 14, 80)):
            ws.column_dimensions[col].width = w
    wb.remove(scratch)
    buf = BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{"dining-sales" if dining else "client-portfolio"}_{(start.isoformat() + "_to_") if start else ""}{d["ref"]}.xlsx"'
    return resp
