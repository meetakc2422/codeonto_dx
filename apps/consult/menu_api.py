"""The menu report (staff only): pick an outlet and an app, read its menu from the app, and get the score, the fixes and the ad advice."""

from datetime import timedelta
from statistics import median

from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.competition import market_api
from apps.competition.errors import upstream_error
from apps.competition.markets import MARKETS
from apps.competition.models import MarketRestaurant
from apps.metrics.models import MetricDaily
from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from . import menu

DAYS = 28
MIN_OPENS = 300  # fewer menu opens than this is too few to judge adding to cart
MIN_PEERS = 3


def _sums(outlet_ids, platform: str, first, last) -> dict:
    """{outlet_id: {kpi: total}} for menu opens, adds to cart and ad spend."""
    rows = (MetricDaily.objects.filter(outlet_id__in=outlet_ids, platform=platform, metric_date__range=(first, last),
                                       kpi__code__in=["menu_views", "add_to_cart", "ad_spend"])
            .values("outlet_id", "kpi__code").annotate(total=Sum("value")))
    out = {}
    for r in rows:
        out.setdefault(r["outlet_id"], {})[r["kpi__code"]] = float(r["total"] or 0)
    return out


def _cart(v: dict) -> float | None:
    opens, carts = v.get("menu_views", 0), v.get("add_to_cart", 0)
    return carts / opens if opens >= MIN_OPENS and 0 < carts <= opens else None


def cart_figures(outlet, platform: str, day) -> dict:
    """{rate, usual, against, ad_week}: adds to cart per menu open over the last 4 weeks, what to compare it with (the client's other
    outlets when there are enough of them, else this outlet's own 4 weeks before), and the ad spend a week."""
    peers = list(BrandOutlet.objects.filter(brand__client_id=outlet.brand.client_id, is_active=True).values_list("id", flat=True))
    now = _sums(peers, platform, day - timedelta(days=DAYS - 1), day)
    mine = now.get(outlet.id, {})
    others = [r for r in (_cart(v) for k, v in now.items() if k != outlet.id) if r is not None]
    usual, against = (median(others), "your other outlets") if len(others) >= MIN_PEERS else (None, "")
    if usual is None:
        before = _cart(_sums([outlet.id], platform, day - timedelta(days=2 * DAYS - 1), day - timedelta(days=DAYS)).get(outlet.id, {}))
        usual, against = (before, "the 4 weeks before") if before is not None else (None, "")
    return {"rate": _cart(mine), "usual": usual, "against": against, "ad_week": round(mine.get("ad_spend", 0) / (DAYS / 7))}


def report(outlet, platform: str, restaurant: MarketRestaurant | None) -> dict:
    out = {"outlet": outlet.id, "platform": platform, "menu": None}
    scored = restaurant and menu.score(restaurant.items, restaurant.combos, platform)
    if not scored:
        return out
    cart = cart_figures(outlet, platform, timezone.localdate() - timedelta(days=1))
    out["menu"] = {**scored, "name": restaurant.name, "read_at": restaurant.menu_refreshed_at, "cart": cart,
                   "ads": menu.ad_advice(scored["score"], cart["rate"], cart["usual"], len(scored["fixes"]))}
    return out


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def menu_report(request):
    """GET ?client=ID: its outlets. GET ?outlet=ID&platform=: the report from the menu last read. POST {outlet, platform}: read the menu
    from the app now, then report."""
    data = request.data if request.method == "POST" else request.query_params
    if not data.get("outlet"):
        rows = BrandOutlet.objects.filter(brand__client_id=data.get("client") or 0, is_active=True).select_related("brand").order_by("brand__name", "area", "id")
        return Response({"outlets": [{"id": o.id, "name": f"{o.brand.name} · {o.area or o.outlet_name}"
                                      + (f" ({o.outlet_name})" if o.outlet_name and o.outlet_name != o.area else "")} for o in rows]})
    outlet = get_object_or_404(BrandOutlet.objects.select_related("brand"), id=data.get("outlet"))
    m = MARKETS.get(data.get("platform") or "zomato")
    if not m:
        return Response({"detail": "Unknown app"}, status=400)
    if request.method == "GET":
        ours = market_api.our_res_id(outlet, m)[0]
        return Response(report(outlet, m.code, MarketRestaurant.objects.filter(platform=m.code, res_id=ours).first() if ours else None))
    if not m.configured():
        return Response({"detail": f"Reading menus from {m.name} isn't set up on this server."}, status=400)
    place = market_api._area(outlet, m) or (market_api._auto_area(outlet, m) and market_api._area(outlet, m))
    if not place:
        return Response({"detail": f"Set the outlet's {m.name} location first, on the Competitors page."}, status=400)
    try:
        ours = market_api.our_res_id(outlet, m, find=True)[0]
        if not ours:
            return Response({"detail": f"This outlet has no {m.name} listing linked. Add it under Brands & Outlets."}, status=400)
        restaurant = market_api.load_menu(m, ours, place, force=True)
    except m.Error as e:
        return upstream_error(e, staff=True)
    return Response(report(outlet, m.code, restaurant))
