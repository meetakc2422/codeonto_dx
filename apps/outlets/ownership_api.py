"""Company owned (COCO) against franchise owned (FOCO), across every brand of one client.

Both groups are read the same way over the same period. Because they differ in size, and a store may have no figures,
each figure also says how many stores it is built from. Rates and averages come from the underlying totals, never from
averaging stores or brands.
"""

from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Count, Sum
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.billing.access import require_page, unlocked
from apps.complaints.models import Complaint
from apps.metrics.http_cache import cached_get
from apps.metrics.models import MetricDaily
from apps.payouts.api import _is_due, _is_paid
from apps.payouts.models import PayoutCycle
from apps.reviews.models import Review
from apps.uptime.models import UptimeDaily

from . import access
from .models import BrandOutlet

PLATFORMS = ["zomato", "swiggy"]  # delivery only: District dining figures would not compare
# billing module -> the totals it unlocks
MODULES = {"marketplace_sales": ("sales", "net_sales", "orders"), "reviews": ("rating_sum", "reviews"),
           "tickets": ("complaints", "refunds"), "store_uptime": ("checks", "online"),
           "reconciliation": ("paid", "to_be_paid", "commissionable", "service_fee")}


def _outlet_totals(ids, start, end, platforms, open_modules) -> dict[int, dict]:
    out: dict[int, dict] = defaultdict(dict)
    if "marketplace_sales" in open_modules:
        names = {"gross_revenue": "sales", "net_revenue": "net_sales", "delivered_orders": "orders"}
        for r in MetricDaily.objects.filter(outlet_id__in=ids, platform_id__in=platforms, metric_date__range=(start, end),
                                            kpi__code__in=names).values("outlet_id", "kpi__code").annotate(v=Sum("value")):
            out[r["outlet_id"]][names[r["kpi__code"]]] = float(r["v"] or 0)
    if "reviews" in open_modules:
        for r in Review.objects.filter(outlet_id__in=ids, platform_id__in=platforms, reviewed_at__date__range=(start, end),
                                       rating__isnull=False).values("outlet_id").annotate(s=Sum("rating"), n=Count("id")):
            out[r["outlet_id"]].update(rating_sum=float(r["s"] or 0), reviews=r["n"])
    if "tickets" in open_modules:
        for r in Complaint.objects.filter(outlet_id__in=ids, platform_id__in=platforms, raised_at__date__range=(start, end)) \
                .values("outlet_id").annotate(n=Count("id"), refunds=Sum("refund_amount")):
            out[r["outlet_id"]].update(complaints=r["n"], refunds=float(r["refunds"] or 0))
    if "store_uptime" in open_modules:
        for r in UptimeDaily.objects.filter(outlet_id__in=ids, platform_id__in=platforms, day__range=(start, end)) \
                .values("outlet_id").annotate(checks=Sum("checks"), online=Sum("online_checks")):
            out[r["outlet_id"]].update(checks=r["checks"] or 0, online=r["online"] or 0)
    if "reconciliation" in open_modules:  # the same payouts the Reconciliation page counts: those ending in the period
        for c in PayoutCycle.objects.filter(outlet_id__in=ids, platform_id__in=platforms, end_date__range=(start, end)) \
                .values_list("outlet_id", "status", "net_payout", "commissionable_total", "service_fee_total"):
            outlet_id, status, net, commissionable, fee = c
            row = out[outlet_id]
            for key, value in (("paid", net if _is_paid(status) else 0), ("to_be_paid", net if _is_due(status) else 0),
                               ("commissionable", commissionable), ("service_fee", fee)):
                row[key] = row.get(key, 0) + float(value or 0)
    return out


def read_query(request):
    """(start, end, platforms) from ?start= &end= &platform=."""
    qp = request.query_params
    try:
        end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
        start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    except ValueError:
        raise ValidationError({"detail": "Dates must be YYYY-MM-DD"})
    return start, end, [qp["platform"]] if qp.get("platform") in PLATFORMS else PLATFORMS


def _ratio(a, b, scale=1, places=2):
    return round(a / b * scale, places) if b else None


def _summary(outlets, totals, open_modules) -> dict:
    """One group's figures. None means there is nothing to go on, which is not the same as zero."""
    rows = [totals.get(o.id, {}) for o in outlets]
    t = {k: sum(r.get(k, 0) for r in rows) for keys in MODULES.values() for k in keys}
    selling = [r for r in rows if "sales" in r or "orders" in r]
    sales, reviews, tickets, uptime, payouts = (m in open_modules for m in MODULES)
    settled = [r for r in rows if "paid" in r]
    has_payouts = payouts and bool(settled)
    has_sales = sales and bool(selling)
    # complaints per order only from stores whose orders we hold, or a store with no sales data would push the rate up
    rated = [r for r in selling if r.get("orders")]
    return {
        "outlets": len(outlets), "outlets_with_sales": len(selling),
        "sales": round(t["sales"]) if has_sales else None,
        "net_sales": round(t["net_sales"]) if has_sales else None,
        "orders": round(t["orders"]) if has_sales else None,
        "sales_per_outlet": _ratio(t["sales"], len(selling), places=0) if sales else None,
        "orders_per_outlet": _ratio(t["orders"], len(selling), places=0) if sales else None,
        "avg_order_value": _ratio(t["sales"], t["orders"], places=0) if sales else None,
        "avg_rating": _ratio(t["rating_sum"], t["reviews"]) if reviews else None,
        "reviews": t["reviews"] if reviews else None,
        "complaints": t["complaints"] if tickets else None,
        "complaints_per_100_orders": _ratio(sum(r.get("complaints", 0) for r in rated), sum(r["orders"] for r in rated), 100)
        if tickets and sales else None,
        "refunds": round(t["refunds"]) if tickets else None,
        "uptime_pct": _ratio(t["online"], t["checks"], 100, 1) if uptime else None,
        "outlets_with_payouts": len(settled),
        "paid": round(t["paid"]) if has_payouts else None,
        "to_be_paid": round(t["to_be_paid"]) if has_payouts else None,
        "payout_per_outlet": _ratio(t["paid"] + t["to_be_paid"], len(settled), places=0) if payouts else None,
        "service_fee": round(t["service_fee"]) if has_payouts and t["commissionable"] else None,
        "service_fee_pct": _ratio(t["service_fee"], t["commissionable"], 100) if payouts else None,
    }


@api_view(["GET"])
@cached_get(60)
def ownership_comparison(request, client_id):
    """?start= &end= &platform=. A login limited to some outlets compares only those."""
    client = access.get_client(request.user, client_id)
    require_page(request.user, client, "ownership")
    start, end, platforms = read_query(request)
    outlets = list(access.in_scope(BrandOutlet.objects.filter(brand__client=client, brand__is_active=True, is_active=True),
                                   request.user, "id").select_related("brand"))
    open_modules = {m for m in MODULES if access.is_staff(request.user) or unlocked(client, m)}
    totals = _outlet_totals([o.id for o in outlets], start, end, platforms, open_modules)

    def split(items):
        return {code: _summary([o for o in items if o.ownership == code], totals, open_modules)
                for code in (BrandOutlet.COCO, BrandOutlet.FOCO)}

    brands = sorted({o.brand for o in outlets if o.ownership}, key=lambda b: b.name.lower())
    return Response({
        "client": client.name, "start": start, "end": end, "platforms": platforms,
        "not_set": sum(not o.ownership for o in outlets),
        "locked": sorted(set(MODULES) - open_modules),
        "total": split(outlets),
        "brands": [{"id": b.id, "name": b.name, **split([o for o in outlets if o.brand_id == b.id])} for b in brands],
    })
