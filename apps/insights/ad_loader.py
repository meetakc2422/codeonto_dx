"""Daily figures for the ad spend model, read from MetricDaily (read only)."""

from collections import defaultdict
from datetime import timedelta

from apps.consult.rules import PLATFORMS, SALES_KPI
from apps.metrics.models import MetricDaily
from apps.outlets.models import BrandOutlet

from .ad_model import AdDay, Day

KPIS = ["delivered_orders", "ad_spend", "discount_given", "gross_revenue", "net_revenue", "ad_impressions", "ad_orders", "ad_sales"]


def days_for(outlets: list[BrandOutlet], end, history: int = 180) -> dict:
    """{(outlet, platform): [Day]} for the days that have both orders and ad spend (a missing spend is not a zero)."""
    v = defaultdict(dict)
    rows = MetricDaily.objects.filter(outlet__in=outlets, platform_id__in=PLATFORMS, kpi__code__in=KPIS, metric_date__range=(end - timedelta(days=history), end))
    for o, p, k, d, val in rows.values_list("outlet_id", "platform_id", "kpi__code", "metric_date", "value"):
        v[(o, p, k)][d] = float(val)
    out = {}
    for o in outlets:
        for p in PLATFORMS:
            orders, spend = v.get((o.id, p, "delivered_orders"), {}), v.get((o.id, p, "ad_spend"), {})
            sales, given = v.get((o.id, p, SALES_KPI[p]), {}), v.get((o.id, p, "discount_given"), {})
            shares = [given[d] / (sales[d] + given[d]) for d in sales if d in given and sales[d] + given[d] > 0]
            mean_share = sum(shares) / len(shares) if shares else 0.0
            days = []
            for d in sorted(set(orders) & set(spend)):
                share = given[d] / (sales[d] + given[d]) if d in sales and d in given and sales[d] + given[d] > 0 else mean_share
                days.append(Day(d, orders[d], spend[d], share))
            if days:
                out[(o, p)] = days
    return out


def ad_days_for(outlets: list[BrandOutlet], end, history: int = 180) -> dict:
    """{(outlet, platform): [AdDay]}: spend with the views, orders and sales the app credits to ads, for the days that have spend."""
    v = defaultdict(dict)
    rows = MetricDaily.objects.filter(outlet__in=outlets, platform_id__in=PLATFORMS, kpi__code__in=["ad_spend", "ad_impressions", "ad_orders", "ad_sales"],
                                      metric_date__range=(end - timedelta(days=history), end))
    for o, p, k, d, val in rows.values_list("outlet_id", "platform_id", "kpi__code", "metric_date", "value"):
        v[(o, p, k)][d] = float(val)
    out = {}
    for o in outlets:
        for p in PLATFORMS:
            spend = v.get((o.id, p, "ad_spend"), {})
            imp, orders, sales = v.get((o.id, p, "ad_impressions"), {}), v.get((o.id, p, "ad_orders"), {}), v.get((o.id, p, "ad_sales"), {})
            days = [AdDay(d, spend[d], imp.get(d), orders.get(d), sales.get(d)) for d in sorted(spend)]
            if days:
                out[(o, p)] = days
    return out


def daily_for(outlet_ids: list[int], platform: str, start, end, kpis: dict) -> dict:
    """{name: {outlet_id: {day: value}}} for the given {name: kpi code} (read only)."""
    out = {name: defaultdict(dict) for name in kpis}
    by_code = {code: name for name, code in kpis.items()}
    rows = MetricDaily.objects.filter(outlet_id__in=outlet_ids, platform_id=platform, kpi__code__in=list(kpis.values()), metric_date__range=(start, end))
    for o, k, d, val in rows.values_list("outlet_id", "kpi__code", "metric_date", "value"):
        out[by_code[k]][o][d] = float(val)
    return out


def drivers_days_for(outlets: list[BrandOutlet], end, history: int = 180) -> dict:
    """{(outlet, platform): [DriverDay]}: orders and ad spend with the things that drive orders, for the days that have both (read only)."""
    from apps.stockouts.models import StockOut
    from apps.uptime.models import UptimeDaily

    from .drivers import DriverDay

    start = end - timedelta(days=history)
    ids = [o.id for o in outlets]
    codes = ["delivered_orders", "ad_spend", "impressions", "ad_impressions", "discount_given", "gross_revenue", "net_revenue", "listing_rating", "avg_prep_time"]
    v = defaultdict(dict)
    for o, p, k, d, val in MetricDaily.objects.filter(outlet_id__in=ids, platform_id__in=PLATFORMS, kpi__code__in=codes, metric_date__range=(start, end)).values_list(
            "outlet_id", "platform_id", "kpi__code", "metric_date", "value"):
        v[(o, p, k)][d] = float(val)
    off = defaultdict(dict)
    for o, p, d, checks, online in UptimeDaily.objects.filter(outlet_id__in=ids, day__range=(start, end), checks__gt=0).values_list("outlet_id", "platform_id", "day", "checks", "online_checks"):
        off[(o, p)][d] = 1 - online / checks
    stock = defaultdict(lambda: defaultdict(float))
    for o, p, d, mins in StockOut.objects.filter(outlet_id__in=ids, log_date__range=(start, end)).values_list("outlet_id", "platform_id", "log_date", "downtime_minutes"):
        stock[(o, p)][d] += (mins or 0) / 60
    out = {}
    for o in outlets:
        for p in PLATFORMS:
            g = lambda k: v.get((o.id, p, k), {})
            orders, spend = g("delivered_orders"), g("ad_spend")
            sales, given = g(SALES_KPI[p]), g("discount_given")
            days = []
            for d in sorted(set(orders) & set(spend)):
                share = given[d] / (sales[d] + given[d]) if d in sales and d in given and sales[d] + given[d] > 0 else None
                days.append(DriverDay(d, orders[d], spend[d], g("impressions").get(d), share, g("listing_rating").get(d), g("avg_prep_time").get(d),
                                      off.get((o.id, p), {}).get(d), stock.get((o.id, p), {}).get(d, 0.0) if (o.id, p) in stock else None, g("ad_impressions").get(d)))
            if days:
                out[(o, p)] = days
    return out
