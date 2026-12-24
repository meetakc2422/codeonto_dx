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
SELECT client_id, metric_date,
  SUM(CASE platform WHEN 'zomato' THEN GREATEST(COALESCE(g, 0) - COALESCE(d, 0), 0) ELSE COALESCE(n, 0) END)
      FILTER (WHERE g IS NOT NULL OR n IS NOT NULL)                                         AS net_sales,
  SUM(CASE platform WHEN 'zomato' THEN COALESCE(g, 0) ELSE COALESCE(n, 0) + COALESCE(d, 0) END)
      FILTER (WHERE g IS NOT NULL OR n IS NOT NULL)                                         AS gross_sales,
  SUM(o) AS orders, SUM(asp) AS ad_spend, SUM(asl) AS ad_sales, SUM(d) AS discounts
FROM od
GROUP BY client_id, metric_date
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


def build(month: date, ref: date, today: date | None = None, platform: str | None = None) -> dict:
    today = today or date.today()
    last = min(month_days(month)[-1], today)
    week_start = ref - timedelta(days=ref.weekday())  # weeks run Monday to Sunday
    # the month before is loaded whole too: the same weekday last week and the same date last month are compared with each day
    first = min((month - timedelta(days=1)).replace(day=1), week_start - timedelta(days=7))
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    index = {d: i for i, d in enumerate(days)}
    shown_from = min(month, week_start)  # a client with figures only before this (the earlier days are there for comparing) is not listed
    from apps.outlets.models import Client

    names = dict(Client.objects.filter(is_demo=False).values_list("id", "name"))
    series: dict[int, dict[str, list]] = {}
    with connection.cursor() as cur:
        cur.execute(_SQL, {"start": first, "end": last, "platform": platform})
        for client_id, day, *values in cur.fetchall():
            if client_id not in names or day not in index:
                continue
            row = series.setdefault(client_id, {m: [None] * len(days) for m in METRICS})
            for metric, v in zip(METRICS, values):
                if v is not None:
                    row[metric][index[day]] = round(float(v), 2)
    clients = [{"id": cid, "name": names[cid], "series": s} for cid, s in series.items()
               if any(v is not None for vals in s.values() for v in vals[index[shown_from]:])]
    clients.sort(key=lambda c: c["name"].lower())
    return {"month": month.isoformat()[:7], "ref": ref.isoformat(), "days": [d.isoformat() for d in days],
            "month_from": index.get(month, 0), "week_from": index[week_start], "ref_index": index.get(ref),
            "metrics": METRICS, "platform": platform or "", "clients": clients}


@api_view(["GET"])
def portfolio(request):
    if not is_staff(request.user):
        raise PermissionDenied("Only Compass staff can see the client portfolio.")
    month, ref = read_params(request)
    platform = request.query_params.get("platform") or None
    if platform not in (None, "zomato", "swiggy"):
        raise ValidationError({"detail": "platform must be zomato or swiggy"})
    return Response(build(month, ref, platform=platform))
