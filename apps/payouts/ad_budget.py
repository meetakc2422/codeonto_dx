"""Weekly ad budgets and whether this week is on course to exceed them. It only warns: nothing is changed on any platform.

Ad figures arrive late (Zomato about a day, Swiggy about two), so the days not in yet, and the rest of the week, are estimated
from what the same weekday cost in the last four weeks. Every answer says up to which day the figures are real."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.billing.access import require_module
from apps.metrics.models import MetricDaily
from apps.outlets.access import get_brand, in_scope, outlet_ids, require_outlet_edit
from apps.outlets.models import BrandOutlet

from .models import AdBudget

PLATFORMS = ("zomato", "swiggy")
STALE_DAYS = 4      # older than this and we do not guess
EARLY_MARGIN = 1.2  # with under two real days, warn only if the projection is this far over
ORDER = {"over": 0, "at_risk": 1, "early": 2, "no_data": 3, "on_track": 4, None: 5}


def project(budget: float | None, daily: dict, today: date) -> dict:
    """`daily` is {date: spend} for one store and platform, over the last five weeks or so."""
    monday = today - timedelta(days=today.weekday())
    week = [monday + timedelta(days=i) for i in range(7)]
    latest = max((d for d in daily if d < today), default=None)
    real = [d for d in week if latest and d <= latest]
    spent = sum(daily.get(d, 0) for d in real)
    out = {"spent": round(spent), "data_up_to": latest.isoformat() if latest else None, "projected": None, "runs_out": None, "status": None}
    if not latest or (today - latest).days > STALE_DAYS:
        return {**out, "status": "no_data" if budget is not None else None}
    recent = [daily[latest - timedelta(days=i)] for i in range(7) if latest - timedelta(days=i) in daily]

    def expected(day: date) -> float:
        same = [daily[day - timedelta(weeks=w)] for w in range(1, 5) if day - timedelta(weeks=w) in daily]
        values = same or recent
        return sum(values) / len(values)

    total, runs_out = 0.0, None
    for day in week:
        total += daily.get(day, 0) if day in real else expected(day)
        if budget is not None and runs_out is None and total >= budget:
            runs_out = day
    out["projected"] = round(total)
    if budget is None:
        return out
    if spent >= budget:
        status = "over"
    elif total <= budget:
        status = "on_track"
    else:
        status = "at_risk" if len(real) >= 2 or total > budget * EARLY_MARGIN else "early"
    out["status"] = status
    out["runs_out"] = runs_out.isoformat() if runs_out and status != "on_track" else None
    return out


def _outlets(request, brand_id):
    brand = get_brand(request.user, brand_id)
    require_module(request.user, brand, "marketplace_ads")
    return in_scope(BrandOutlet.objects.filter(brand=brand, is_active=True), request.user, "pk")


def _may_edit(user, outlet_id: int) -> bool:
    try:
        require_outlet_edit(user, outlet_id)
        return True
    except Exception:  # noqa: BLE001  PermissionDenied: shown as read-only
        return False


@api_view(["GET", "POST"])
def ad_budgets(request, brand_id):
    outlets = _outlets(request, brand_id)
    if request.method == "POST":
        return _save(request, outlets)
    qp = request.query_params
    if outlet_ids(qp.get("outlet_id")):
        outlets = outlets.filter(pk__in=outlet_ids(qp.get("outlet_id")))
    platforms = [qp["platform"]] if qp.get("platform") in PLATFORMS else list(PLATFORMS)
    outlets = list(outlets.order_by("city", "area", "outlet_name"))
    today = timezone.localdate()
    daily = defaultdict(dict)
    for o, p, d, v in MetricDaily.objects.filter(outlet__in=outlets, platform_id__in=platforms, kpi__code="ad_spend",
                                                 metric_date__gte=today - timedelta(days=42)).values_list("outlet_id", "platform_id", "metric_date", "value"):
        daily[o, p][d] = float(v)
    budgets = {(b.outlet_id, b.platform_id): float(b.weekly_amount) for b in AdBudget.objects.filter(outlet__in=outlets)}
    rows = []
    for o in outlets:
        edit = _may_edit(request.user, o.pk)
        for p in platforms:
            if not getattr(o, f"{p}_id"):
                continue
            budget = budgets.get((o.pk, p))
            rows.append({"outlet_id": o.pk, "outlet": o.area or o.outlet_name, "city": o.city, "platform": p, "budget": budget,
                         "can_edit": edit, **project(budget, daily.get((o.pk, p), {}), today)})
    rows.sort(key=lambda r: (ORDER[r["status"]], -((r["projected"] or 0) - (r["budget"] or 0))))
    monday = today - timedelta(days=today.weekday())
    return Response({"week_start": monday.isoformat(), "week_end": (monday + timedelta(days=6)).isoformat(), "rows": rows})


def _save(request, outlets):
    """{"items": [{"outlet_id", "platform", "amount"}]}; an empty amount removes the budget. All or nothing."""
    items = request.data.get("items")
    if not isinstance(items, list) or not items:
        return Response({"detail": "Nothing to save."}, status=400)
    mine = {o.pk: o for o in outlets}
    changes = []
    for item in items:
        try:
            outlet, platform = mine[int(item["outlet_id"])], item["platform"]
            raw = str(item.get("amount") if item.get("amount") is not None else "").strip()
            amount = Decimal(raw).quantize(Decimal("0.01")) if raw else None
            if platform not in PLATFORMS or (amount is not None and not 0 < amount < Decimal("100000000")):
                raise ValueError
        except (KeyError, TypeError, ValueError, InvalidOperation):
            return Response({"detail": "Each budget must be an amount above zero, for one of your outlets."}, status=400)
        require_outlet_edit(request.user, outlet.pk)
        changes.append((outlet, platform, amount))
    for outlet, platform, amount in changes:
        if amount is None:
            AdBudget.objects.filter(outlet=outlet, platform_id=platform).delete()
        else:
            AdBudget.objects.update_or_create(outlet=outlet, platform_id=platform, defaults={"weekly_amount": amount, "updated_by": request.user})
    return Response({"saved": len(changes)})
