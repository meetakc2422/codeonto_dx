from datetime import date, timedelta

from django.db import connection
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.masters.models import Kpi
from apps.outlets.access import get_brand, in_scope, outlet_limit, outlet_ids

from .rollups import rollup_review_metrics
from .http_cache import cached_get

# Aggregates metric_daily by each KPI's own rule. 'last' takes each outlet/platform's
# latest value in the window, then sums counts or averages everything else, weighted by each row's weight (1 unless
# set, so a plain average; listing_rating carries its number of ratings so the brand rating is a weighted average).
_AGG_FILTER = """
  FROM {source} md
  JOIN kpis k ON k.id = md.kpi_id
  JOIN modules m ON m.id = k.module_id
  JOIN brand_outlets bo ON bo.id = md.outlet_id
  WHERE bo.brand_id = %(brand_id)s
    AND md.metric_date BETWEEN %(start)s AND %(end)s
    AND (%(outlet_id)s::bigint[] IS NULL OR md.outlet_id = ANY(%(outlet_id)s::bigint[]))
    AND (%(allowed)s::bigint[] IS NULL OR md.outlet_id = ANY(%(allowed)s::bigint[]))
    AND (%(platform)s::text IS NULL OR md.platform = %(platform)s)
    AND (%(platform)s::text IS NOT NULL OR md.platform <> 'district' OR k.code NOT IN ('listing_rating', 'rating_count'))
    AND (%(module)s::text IS NULL OR m.code = %(module)s)
    AND (%(kpi)s::text IS NULL OR k.code = %(kpi)s)"""

# Zomato's "Sales" (stored as gross_revenue) is already after the restaurant's discounts: checked on 2026-12-22 against its own order
# totals (it matches the orders' total after discount, not their total before it). So Zomato's net revenue is that Sales, copied when
# read (never stored). Used only where Net Revenue is asked for by name or by the Sales module, so totals that add gross_revenue
# (Zomato) and net_revenue (Swiggy), like the home page's Sales, never count Zomato twice.
_WITH_ZOMATO_NET = """(
  SELECT outlet_id, platform, kpi_id, metric_date, value, weight FROM metric_daily
  UNION ALL
  SELECT g.outlet_id, g.platform, nk.id, g.metric_date, g.value, g.weight
  FROM metric_daily g
  JOIN kpis gk ON gk.id = g.kpi_id AND gk.code = 'gross_revenue'
  JOIN kpis nk ON nk.code = 'net_revenue'
  WHERE g.platform = 'zomato' AND g.value IS NOT NULL
    AND g.metric_date BETWEEN %(start)s AND %(end)s
    AND g.outlet_id IN (SELECT id FROM brand_outlets WHERE brand_id = %(brand_id)s)
    AND NOT EXISTS (SELECT 1 FROM metric_daily n WHERE n.outlet_id = g.outlet_id AND n.platform = g.platform
                    AND n.kpi_id = nk.id AND n.metric_date = g.metric_date)
  UNION ALL
  -- Gross Sales, before the restaurant's discounts: each app's sales plus its discount given (Zomato's discount arrives about two days
  -- after its sales, so until then a recent day shows gross = net)
  SELECT s.outlet_id, s.platform, gs.id, s.metric_date, s.value + COALESCE(d.value, 0), s.weight
  FROM metric_daily s
  JOIN kpis sk ON sk.id = s.kpi_id AND sk.code IN ('gross_revenue', 'net_revenue')
  JOIN kpis gs ON gs.code = 'gross_sales'
  LEFT JOIN metric_daily d ON d.outlet_id = s.outlet_id AND d.platform = s.platform AND d.metric_date = s.metric_date
    AND d.kpi_id = (SELECT id FROM kpis WHERE code = 'discount_given')
  WHERE s.value IS NOT NULL AND s.platform IN ('zomato', 'swiggy')
    AND ((s.platform = 'zomato' AND sk.code = 'gross_revenue') OR (s.platform = 'swiggy' AND sk.code = 'net_revenue'))
    AND s.metric_date BETWEEN %(start)s AND %(end)s
    AND s.outlet_id IN (SELECT id FROM brand_outlets WHERE brand_id = %(brand_id)s)
)"""


# Discount as a share of ALL sales before discounts (Zomato's own "Effective discount", discount_pct_revenue, looks only at discounted orders).
# Zomato's Sales is already after discounts, so the base is Sales plus Discount given. Also worked out when read: weighted by that base, so any
# period or set of outlets comes to total discount / total before discounts. A day counts only when both figures are in, because Zomato's
# discounts arrive about two days after its sales.
_DISCOUNT_OF_SALES = """
  SELECT g.outlet_id, g.platform, sk.id, g.metric_date, 100.0 * d.value / (g.value + d.value), g.value + d.value
  FROM metric_daily g
  JOIN kpis gk ON gk.id = g.kpi_id AND gk.code = 'gross_revenue'
  JOIN kpis sk ON sk.code = 'discount_pct_sales'
  JOIN metric_daily d ON d.outlet_id = g.outlet_id AND d.platform = g.platform AND d.metric_date = g.metric_date
    AND d.kpi_id = (SELECT id FROM kpis WHERE code = 'discount_given')
  WHERE g.value > 0
    AND g.metric_date BETWEEN %(start)s AND %(end)s
    AND g.outlet_id IN (SELECT id FROM brand_outlets WHERE brand_id = %(brand_id)s)"""


def _source(module, kpi) -> str:
    if module == "marketplace_discounts" or kpi == "discount_pct_sales":
        return f"(SELECT outlet_id, platform, kpi_id, metric_date, value, weight FROM metric_daily UNION ALL {_DISCOUNT_OF_SALES})"
    return _WITH_ZOMATO_NET if module == "marketplace_sales" or kpi in ("net_revenue", "gross_sales") else "metric_daily"


# Two separate aggregates, glued together: the ordinary KPIs (sums and averages) are one plain GROUP BY that the database can hash,
# and only the few 'last' KPIs (latest value per outlet and platform) pay for numbering rows with a window function.
_AGG_SQL = """
SELECT k.code, k.name, k.unit, k.higher_is_better, m.code AS module{outer_d}{outer_o}, agg.value
FROM (
  SELECT md.kpi_id{inner_d}{inner_o},
    CASE k.aggregation
      WHEN 'sum'          THEN SUM(md.value)
      WHEN 'avg'          THEN AVG(md.value)
      WHEN 'weighted_avg' THEN SUM(md.value * COALESCE(md.weight, 1)) / NULLIF(SUM(COALESCE(md.weight, 1)), 0)
      WHEN 'max'          THEN MAX(md.value)
      WHEN 'min'          THEN MIN(md.value)
    END AS value
  {filter} AND k.aggregation <> 'last'
  GROUP BY md.kpi_id, k.aggregation{inner_d}{inner_o}
  UNION ALL
  SELECT kpi_id{plain_d}{plain_o},
    CASE WHEN is_count THEN SUM(value) FILTER (WHERE rn = 1)
         ELSE SUM(value * w) FILTER (WHERE rn = 1) / NULLIF(SUM(w) FILTER (WHERE rn = 1), 0) END AS value
  FROM (
    SELECT md.kpi_id, (k.unit = 'count') AS is_count, md.outlet_id, md.platform, md.metric_date, md.value, COALESCE(md.weight, 1) AS w,
           ROW_NUMBER() OVER (PARTITION BY md.kpi_id, md.outlet_id, md.platform{inner_d} ORDER BY md.metric_date DESC) AS rn
    {filter} AND k.aggregation = 'last'
  ) last_rows
  GROUP BY kpi_id, is_count{plain_d}{plain_o}
) agg
JOIN kpis k ON k.id = agg.kpi_id
JOIN modules m ON m.id = k.module_id
ORDER BY m.code, k.sort_order{outer_d}{outer_o}
"""


def _aggregate(by_date: bool, by_outlet: bool = False, **params) -> list[dict]:
    source = _source(params.get("module"), params.get("kpi"))
    sql = _AGG_SQL.format(filter=_AGG_FILTER.format(source=source),
                          inner_d=", md.metric_date" if by_date else "", inner_o=", md.outlet_id" if by_outlet else "",
                          plain_d=", metric_date" if by_date else "", plain_o=", outlet_id" if by_outlet else "",
                          outer_d=", agg.metric_date" if by_date else "", outer_o=", agg.outlet_id" if by_outlet else "")
    params = {"outlet_id": None, "platform": None, "module": None, "kpi": None, "allowed": None, **params}
    if isinstance(params["outlet_id"], int):  # one outlet passed directly (leaderboard): the SQL takes a list
        params["outlet_id"] = [params["outlet_id"]]
    with connection.cursor() as cur:
        cur.execute(sql, params)
        cols = [c.name for c in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    for r in rows:
        r["value"] = float(r["value"]) if r["value"] is not None else None
    return rows


def _range(request) -> tuple[date, date]:
    end = date.fromisoformat(request.query_params["end"]) if request.query_params.get("end") else date.today()
    start = (date.fromisoformat(request.query_params["start"]) if request.query_params.get("start")
             else end - timedelta(days=29))
    return start, end


def _filters(request) -> dict:
    qp = request.query_params
    limit = outlet_limit(request.user)
    return {"outlet_id": outlet_ids(qp.get("outlet_id")),
            "platform": qp.get("platform") or None, "module": qp.get("module") or None,
            "allowed": None if limit is None else sorted(limit)}


def _closed_modules(user, brand) -> set:
    """Module codes this login may not see figures of: not in the client's plan, or switched off for the client. Staff see all."""
    from apps.billing.access import unlocked
    from apps.outlets.access import is_staff

    if is_staff(user):
        return set()
    return {code for code in Kpi.objects.values_list("module__code", flat=True).distinct() if not unlocked(brand.client, code)}


@api_view(["GET"])
@cached_get(60)
def brand_kpis(request, brand_id):
    """KPI cards: value for the period and change vs the same-length previous period."""
    brand = get_brand(request.user, brand_id)
    start, end = _range(request)
    if end < start:
        return Response({"detail": "end must be on or after start"}, status=400)
    span = end - start + timedelta(days=1)
    f = _filters(request)
    closed = _closed_modules(request.user, brand)
    current = [r for r in _aggregate(False, brand_id=brand_id, start=start, end=end, **f) if r["module"] not in closed]
    if f["module"] == "marketplace_sales":  # Zomato's Sales is the same number as its Net Revenue: the tab shows Gross Sales and Net Revenue instead
        current = [r for r in current if r["code"] != "gross_revenue"]
    previous = {r["code"]: r["value"] for r in
                _aggregate(False, brand_id=brand_id, start=start - span, end=start - timedelta(days=1), **f)}
    with connection.cursor() as cur:  # which platforms actually supply each KPI in this window (an EXISTS per KPI and platform: it stops at the first row)
        cur.execute(("""SELECT k.code, array_agg(p.code ORDER BY p.code)
                       FROM kpis k CROSS JOIN platforms p
                       WHERE EXISTS (SELECT 1 FROM {source} md JOIN brand_outlets bo ON bo.id = md.outlet_id
                                     WHERE md.kpi_id = k.id AND md.platform = p.code AND bo.brand_id = %(b)s AND md.metric_date BETWEEN %(s)s AND %(e)s
                                       AND (%(o)s::bigint[] IS NULL OR md.outlet_id = ANY(%(o)s::bigint[])) AND (%(p)s::text IS NULL OR md.platform = %(p)s) AND (%(p)s::text IS NOT NULL OR md.platform <> 'district' OR k.code NOT IN ('listing_rating', 'rating_count'))
                                       AND (%(a)s::bigint[] IS NULL OR md.outlet_id = ANY(%(a)s::bigint[])))
                       GROUP BY k.code""").replace("{source}", _source(f["module"], None)), {"b": brand_id, "brand_id": brand_id, "start": start, "end": end, "s": start, "e": end, "o": f["outlet_id"], "p": f["platform"], "a": f["allowed"]})
        platforms = {code: [p for p in plats if p] for code, plats in cur.fetchall()}
    for r in current:
        r["platforms"] = platforms.get(r["code"], [])
        prev = previous.get(r["code"])
        r["previous_value"] = prev
        r["change_pct"] = (round((r["value"] - prev) / abs(prev) * 100, 2)
                           if prev not in (None, 0) and r["value"] is not None else None)
    return Response({"start": start, "end": end, "kpis": current})


# how far a KPI must move the wrong way before it counts as a drop, by unit: points for percentages, stars for ratings,
# a share of the earlier value for everything else (and a floor on that value, so 2 orders -> 1 isn't an alert)
_MIN_MOVE = {"percent": 5.0, "rating": 0.3}
_MIN_PCT = 20.0
_MIN_BASE = {"count": 20, "currency": 2000, "seconds": 60, "minutes": 2, "ratio": 0.0}


@api_view(["GET"])
@cached_get(60)
def brand_drops(request, brand_id):
    """The biggest wrong-way moves of each outlet's KPIs against the previous period of the same length, worst first:
    [{outlet_id, outlet, city, code, name, module, unit, value, previous, change_pct, severity}]."""
    brand = get_brand(request.user, brand_id)
    start, end = _range(request)
    span = end - start + timedelta(days=1)
    f = _filters(request)
    closed = _closed_modules(request.user, brand)
    cur = [r for r in _aggregate(False, True, brand_id=brand_id, start=start, end=end, **f) if r["module"] not in closed]
    prev = {(r["outlet_id"], r["code"]): r["value"] for r in
            _aggregate(False, True, brand_id=brand_id, start=start - span, end=start - timedelta(days=1), **f)}
    outlets = {o.id: o for o in in_scope(brand.outlets.filter(is_active=True), request.user, "id")}
    out = []
    for r in cur:
        o, v, p = outlets.get(r["outlet_id"]), r["value"], prev.get((r["outlet_id"], r["code"]))
        if o is None or v is None or p is None:
            continue
        move = (v - p) if r["higher_is_better"] else (p - v)  # negative = got worse
        if move >= 0:
            continue
        unit = r["unit"]
        if unit in _MIN_MOVE:
            if -move < _MIN_MOVE[unit]:
                continue
            pct = round(move / abs(p) * 100, 1) if p else None
            size = -move / _MIN_MOVE[unit]
        else:
            if not p or abs(p) < _MIN_BASE.get(unit, 0) or -move / abs(p) * 100 < _MIN_PCT:
                continue
            pct = round(move / abs(p) * 100, 1)
            size = -move / abs(p) * 100 / _MIN_PCT
        out.append({"outlet_id": o.id, "outlet": o.display_name.split(" · ", 1)[-1], "city": o.city, "code": r["code"], "name": r["name"],
                    "module": r["module"], "unit": unit, "higher_is_better": r["higher_is_better"], "value": v, "previous": p, "change_pct": pct,
                    "severity": "critical" if size >= 2.5 else "warning", "_size": size})
    out.sort(key=lambda x: -x["_size"])
    for x in out:
        del x["_size"]
    return Response({"start": start, "end": end, "drops": out[:200]})


@api_view(["GET"])
def kpi_trend(request, brand_id, kpi_code):
    from apps.billing.access import require_module

    kpi = get_object_or_404(Kpi.objects.select_related("module"), code=kpi_code)
    require_module(request.user, get_brand(request.user, brand_id), kpi.module.code)
    start, end = _range(request)
    f = {**_filters(request), "module": None}
    rows = _aggregate(True, brand_id=brand_id, start=start, end=end, kpi=kpi_code, **f)
    return Response([{"date": r["metric_date"], "value": r["value"]} for r in rows])


@api_view(["GET"])
def leaderboard(request, brand_id, kpi_code):
    """Rank a brand's outlets on one KPI."""
    from apps.billing.access import require_module

    kpi = get_object_or_404(Kpi.objects.select_related("module"), code=kpi_code)
    brand = get_brand(request.user, brand_id)
    require_module(request.user, brand, kpi.module.code)
    start, end = _range(request)
    limit = outlet_limit(request.user)
    # one query for every outlet's figure (it used to be one query per outlet)
    values = {r["outlet_id"]: r["value"] for r in _aggregate(False, by_outlet=True, brand_id=brand_id, start=start, end=end, kpi=kpi_code,
                                                             allowed=None if limit is None else sorted(limit))}
    rows = [{"id": o.id, "name": o.display_name.split(" · ", 1)[-1], "city": o.city, "value": values.get(o.id)}
            for o in in_scope(brand.outlets.filter(is_active=True), request.user, "id")]
    sign = -1 if kpi.higher_is_better else 1
    rows.sort(key=lambda r: (r["value"] is None, sign * (r["value"] or 0)))
    return Response(rows)


@api_view(["GET"])
@cached_get(60)
def outlet_table(request, brand_id):
    """Every outlet's figure for every KPI of one module, with the same-length period before, so a page can show its totals
    broken down by outlet side by side. ?module=<code> is required; the outlet, platform and date filters work as on the KPI cards."""
    brand = get_brand(request.user, brand_id)
    module = request.query_params.get("module")
    if not module:
        return Response({"detail": "module is required"}, status=400)
    start, end = _range(request)
    if end < start:
        return Response({"detail": "end must be on or after start"}, status=400)
    span = end - start + timedelta(days=1)
    f = {**_filters(request), "module": module}
    now = _aggregate(False, by_outlet=True, brand_id=brand_id, start=start, end=end, **f)
    before = _aggregate(False, by_outlet=True, brand_id=brand_id, start=start - span, end=start - timedelta(days=1), **f)
    kpis, values = {}, {}
    for r in now:
        kpis.setdefault(r["code"], {"code": r["code"], "name": r["name"], "unit": r["unit"], "higher_is_better": r["higher_is_better"]})
        values.setdefault(r["outlet_id"], {})[r["code"]] = {"value": r["value"], "previous": None}
    for r in before:
        cell = values.get(r["outlet_id"], {}).get(r["code"])
        if cell is not None:
            cell["previous"] = r["value"]
    outlets = [{"id": o.id, "name": o.display_name.split(" · ", 1)[-1], "city": o.city, "values": values[o.id]}
               for o in in_scope(brand.outlets.filter(is_active=True), request.user, "id") if o.id in values]
    order = {k: i for i, k in enumerate(Kpi.objects.filter(module__code=module).order_by("sort_order").values_list("code", flat=True))}
    return Response({"start": start, "end": end, "kpis": sorted(kpis.values(), key=lambda k: order.get(k["code"], 999)), "outlets": outlets})


@api_view(["POST"])
def run_review_rollup(request, brand_id):
    get_brand(request.user, brand_id, manage=True)
    start, end = _range(request)
    return Response({"rows_written": rollup_review_metrics(brand_id, start, end)})
