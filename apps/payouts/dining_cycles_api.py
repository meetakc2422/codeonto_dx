"""Dining payouts for the Reconciliation page, from Zomato's payout cycles (collector zomato.dining_cycles): what each
payout was, the orders in it, and the ads and other lines taken from or added to it. Any outlet with saved cycles is shown."""

from decimal import Decimal

from django.db.models import Count, Q, Sum
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets.access import get_brand, in_scope, outlet_ids
from apps.outlets.models import BrandOutlet

from .models import DiningCycleAdjustment as Line, DiningCycleOrder as Order, DiningPayoutCycle as Cycle

MAX_CYCLES, MAX_ROWS = 300, 500


def _f(x) -> float:
    return float(x or Decimal(0))


def _outlets(user, brand_id):
    return in_scope(BrandOutlet.objects.filter(brand_id=brand_id, is_active=True), user, "id")


def has_cycles(user, brand_id) -> bool:
    return Cycle.objects.filter(outlet__in=_outlets(user, brand_id)).exists()


def _cycle_row(c, names) -> dict:
    return {"id": c.id, "outlet": names.get(c.outlet_id, c.res_id), "payout_date": c.payout_date, "start": c.start_date, "end": c.end_date,
            "status": c.status, "utr": c.utr_number, "orders": c.order_count, "gross": _f(c.gross_total), "ads": _f(c.ads_net),
            "other": _f(c.other_net), "payout": _f(c.payout_amount), "difference": _f(c.difference), "complete": c.complete}


@api_view(["GET"])
def brand_dining_cycles(request, brand_id):
    get_brand(request.user, brand_id)
    outlets = _outlets(request.user, brand_id)
    ids = outlet_ids(request.query_params.get("outlet_id"))
    if ids:
        outlets = outlets.filter(id__in=ids)
    outlets = list(outlets.select_related("brand"))
    names = {o.id: o.display_name for o in outlets}
    cycles = Cycle.objects.filter(outlet__in=outlets)

    wanted = request.query_params.get("cycle")
    if wanted:  # one payout's orders and lines (looked up inside this brand's cycles only)
        c = cycles.filter(id=int(wanted)).first() if wanted.isdigit() else None
        if not c:
            return Response({"detail": "No such payout"}, status=404)
        orders = c.orders.order_by("-order_date", "id")
        return Response({
            "orders": [{"id": o.transaction_id, "date": o.order_date, "type": o.transaction_type, "bill": _f(o.bill_amount),
                        "commissionable": _f(o.commissionable_amount), "commission": _f(o.commission_amount), "net": _f(o.net_revenue)}
                       for o in orders[:MAX_ROWS]],
            "order_count": orders.count(),
            "breakdown": c.breakdown, "payout": _cycle_row(c, names),
            "lines": [{"section": x.section, "kind": x.kind, "details": x.details, "campaign": x.campaign_id, "order": x.order_id,
                       "date": x.line_date, "amount": _f(x.amount)} for x in c.adjustments.order_by("section", "-line_date", "id")[:MAX_ROWS]],
            "line_count": c.adjustments.count()})

    start, end = request.query_params.get("start"), request.query_params.get("end")
    if start:
        cycles = cycles.filter(payout_date__gte=start)
    if end:
        cycles = cycles.filter(payout_date__lte=end)
    orders = Order.objects.filter(cycle__in=cycles)
    sums = {"n": Count("id"), "bill": Sum("bill_amount"), "commission": Sum("commission_amount"), "net": Sum("net_revenue")}
    per_outlet = {r["cycle__outlet_id"]: r for r in orders.values("cycle__outlet_id").annotate(**sums)}
    totals = {"cycles": Count("id"), "ads": Sum("ads_net"), "other": Sum("other_net"), "payout": Sum("payout_amount"),
              "incomplete": Count("id", filter=Q(complete=False))}
    money = lambda c, o: {"cycles": c["cycles"], "orders": o.get("n", 0), "bill": _f(o.get("bill")), "commission": _f(o.get("commission")),
                          "net": _f(o.get("net")), "ads": _f(c["ads"]), "other": _f(c["other"]), "payout": _f(c["payout"]),
                          "incomplete": c["incomplete"]}
    rows = [{"outlet_id": r["outlet_id"], "name": names[r["outlet_id"]], **money(r, per_outlet.get(r["outlet_id"], {}))}
            for r in cycles.values("outlet_id").annotate(**totals).order_by("-payout")]
    advance = Line.objects.filter(cycle__in=cycles, details="ADVANCE_REVERSE").aggregate(x=Sum("amount"))["x"]
    return Response({"summary": {**money(cycles.aggregate(**totals), orders.aggregate(**sums)), "advance_reversed": _f(advance)},
                     "outlets": rows, "cycles": [_cycle_row(c, names) for c in cycles.order_by("-payout_date", "outlet_id")[:MAX_CYCLES]]})
