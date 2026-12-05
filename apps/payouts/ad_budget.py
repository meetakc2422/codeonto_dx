"""Weekly ad budgets: how much is used, and (for SocialSpork staff only) whether this week is on course to exceed one.
It only warns: nothing is changed on any platform.

"Budget used" and "80% used" are actual spend. The forecast is spend so far plus the last 7 days' average for each day left:
a guess, so client logins never get it. Ad figures arrive late (Zomato about a day, Swiggy about two), so every answer says
up to which day the figures are real."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.billing.access import require_module
from apps.metrics.models import MetricDaily
from apps.outlets.access import get_brand, in_scope, is_staff, outlet_ids, require_manage, require_outlet_edit
from apps.outlets.models import BrandOutlet

from .models import AdBudget, AdBudgetHistory

PLATFORMS = ("zomato", "swiggy")
STALE_DAYS = 4      # older than this and we do not guess
EARLY_MARGIN = 1.2  # before Wednesday's figures are in, warn only if the forecast is this far over
NEAR = 0.8          # share of the budget actually spent that is worth a warning
FIRM_DAYS = 3       # Monday to Wednesday
PAST_WEEKS = 8
ORDER = {"over": 0, "near": 1, "at_risk": 2, "early": 3, "no_data": 4, "on_track": 5, "within": 5, None: 6}


def project(budget: float | None, daily: dict, today: date) -> dict:
    """`daily` is {date: spend} for one store and platform, over the last two weeks or so."""
    monday = today - timedelta(days=today.weekday())
    week = [monday + timedelta(days=i) for i in range(7)]
    latest = max((d for d in daily if d < today), default=None)
    real = [d for d in week if latest and d <= latest]
    spent = sum(daily.get(d, 0) for d in real)
    out = {"spent": round(spent), "data_up_to": latest.isoformat() if latest else None, "projected": None, "runs_out": None, "status": None}
    if not latest or (today - latest).days > STALE_DAYS:
        return {**out, "status": "no_data" if budget is not None else None}
    recent = [daily[latest - timedelta(days=i)] for i in range(7) if latest - timedelta(days=i) in daily]
    rate = sum(recent) / len(recent)

    total, runs_out = 0.0, None
    for day in week:
        total += daily.get(day, 0) if day in real else rate
        if budget is not None and runs_out is None and total >= budget:
            runs_out = day
    out["projected"] = round(total)
    if budget is None:
        return out
    if spent >= budget:
        status = "over"
    elif spent >= budget * NEAR:
        status = "near"
    elif total <= budget:
        status = "on_track"
    else:
        status = "at_risk" if len(real) >= FIRM_DAYS or total > budget * EARLY_MARGIN else "early"
    out["status"] = status
    out["runs_out"] = runs_out.isoformat() if runs_out and status != "on_track" else None
    return out


def facts_only(row: dict) -> dict:
    """The same row without anything forecast: what a client login sees."""
    status = "within" if row["status"] in ("on_track", "early", "at_risk") else row["status"]
    return {**row, "projected": None, "runs_out": None, "status": status}


def _outlets(request, brand_id):
    brand = get_brand(request.user, brand_id)
    require_module(request.user, brand, "marketplace_ads")
    require_manage(request.user)  # budgets are for SocialSpork staff and the client's admins only
    return in_scope(BrandOutlet.objects.filter(brand=brand, is_active=True), request.user, "pk")


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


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
    staff = is_staff(request.user)
    for o in outlets:
        edit = _may_edit(request.user, o.pk)
        for p in platforms:
            if not getattr(o, f"{p}_id"):
                continue
            budget = budgets.get((o.pk, p))
            figures = project(budget, daily.get((o.pk, p), {}), today)
            rows.append({"outlet_id": o.pk, "outlet": o.area or o.outlet_name, "city": o.city, "platform": p, "budget": budget,
                         "can_edit": edit, **(figures if staff else facts_only(figures))})
    rows.sort(key=lambda r: (ORDER[r["status"]], -(r["spent"] / r["budget"] if r["budget"] else 0)))
    monday = today - timedelta(days=today.weekday())
    return Response({"week_start": monday.isoformat(), "week_end": (monday + timedelta(days=6)).isoformat(), "forecast": staff, "rows": rows})


def past_week(budget: float | None, daily: dict, monday: date) -> dict:
    """One finished week. Going over is certain even with days missing; staying within is not."""
    have = [daily[monday + timedelta(days=i)] for i in range(7) if monday + timedelta(days=i) in daily]
    spent = round(sum(have))
    if not have:
        status = "no_data"
    elif budget is None:
        status = "none"
    elif spent > budget:
        status = "over"
    else:
        status = "within" if len(have) == 7 else "incomplete"
    return {"week_start": monday.isoformat(), "week_end": (monday + timedelta(days=6)).isoformat(), "budget": budget,
            "spent": spent if have else None, "days": len(have), "status": status}


@api_view(["GET"])
def ad_budget_history(request, brand_id):
    """The last finished weeks for each store and platform: spend against the budget that applied then."""
    outlets = _outlets(request, brand_id)
    qp = request.query_params
    if outlet_ids(qp.get("outlet_id")):
        outlets = outlets.filter(pk__in=outlet_ids(qp.get("outlet_id")))
    platforms = [qp["platform"]] if qp.get("platform") in PLATFORMS else list(PLATFORMS)
    outlets = list(outlets.order_by("city", "area", "outlet_name"))
    this_week = _monday(timezone.localdate())
    weeks = [this_week - timedelta(days=7 * i) for i in range(1, PAST_WEEKS + 1)]  # newest first
    daily = defaultdict(dict)
    for o, p, d, v in MetricDaily.objects.filter(outlet__in=outlets, platform_id__in=platforms, kpi__code="ad_spend",
                                                 metric_date__range=(weeks[-1], this_week - timedelta(days=1))).values_list("outlet_id", "platform_id", "metric_date", "value"):
        daily[o, p][d] = float(v)
    changes = defaultdict(list)
    for h in AdBudgetHistory.objects.filter(outlet__in=outlets, platform_id__in=platforms).order_by("week_start"):
        changes[h.outlet_id, h.platform_id].append((h.week_start, None if h.weekly_amount is None else float(h.weekly_amount)))
    rows = []
    for o in outlets:
        for p in platforms:
            key = (o.pk, p)
            if not getattr(o, f"{p}_id") or not (daily.get(key) or changes.get(key)):
                continue
            judged = [past_week(next((a for w, a in reversed(changes.get(key, [])) if w <= monday), None), daily.get(key, {}), monday) for monday in weeks]
            rows.append({"outlet_id": o.pk, "outlet": o.area or o.outlet_name, "city": o.city, "platform": p,
                         "has_budget": key in changes, "weeks": judged})
    rows.sort(key=lambda r: not r["has_budget"])  # stores with a budget first
    return Response({"rows": rows})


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
    monday = _monday(timezone.localdate())
    for outlet, platform, amount in changes:
        if amount is not None or AdBudget.objects.filter(outlet=outlet, platform_id=platform).exists():
            AdBudgetHistory.objects.update_or_create(outlet=outlet, platform_id=platform, week_start=monday,
                                                     defaults={"weekly_amount": amount, "updated_by": request.user})
        if amount is None:
            AdBudget.objects.filter(outlet=outlet, platform_id=platform).delete()
        else:
            AdBudget.objects.update_or_create(outlet=outlet, platform_id=platform, defaults={"weekly_amount": amount, "updated_by": request.user})
    return Response({"saved": len(changes)})
