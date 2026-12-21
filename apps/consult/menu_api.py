"""The menu report (staff only): pick an outlet and an app, read its menu from the app, and get the score, the fixes and the ad advice."""

from datetime import timedelta
import time
from statistics import median

from django.db.models import Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.competition import market_api
from apps.competition.errors import upstream_error
from apps.competition.markets import MARKETS
from apps.competition.models import MarketCompetitor, MarketRestaurant
from apps.metrics.models import MetricDaily
from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from . import menu, menu_facts
from .models import ZomatoMenuScore

DAYS = 28
MIN_OPENS = 300  # fewer menu opens than this is too few to judge adding to cart
MIN_PEERS = 3
RIVAL_FRESH = timedelta(days=7)
RIVAL_READS = 8  # competitor menus read in one go, one at a time: more in a hurry gets the server blocked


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
    z = zomato_score(outlet) if platform == "zomato" else None
    out = {"outlet": outlet.id, "platform": platform, "menu": None, "zomato": z}
    scored = restaurant and menu.score(restaurant.items, restaurant.combos, platform)
    if not scored:
        return out
    cart = cart_figures(outlet, platform, timezone.localdate() - timedelta(days=1))
    out["menu"] = {**scored, "name": restaurant.name, "read_at": restaurant.menu_refreshed_at, "cart": cart,
                   "ads": menu.ad_advice(z["score"] if z else scored["score"], cart["rate"], cart["usual"], len(scored["fixes"]))}
    return out


def _read_rivals(outlet, m, ours: str, place: dict) -> dict:
    """Read the menus that can't be compared yet or are old (ours first), a few at a time, then compare. waiting says how many are left."""
    ids = [ours] + [c.restaurant.res_id for c in MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code).select_related("restaurant")]
    saved = {r.res_id: r for r in MarketRestaurant.objects.filter(platform=m.code, res_id__in=ids)}
    old = timezone.now() - RIVAL_FRESH
    todo = [i for i in ids if i not in saved or not saved[i].menu_refreshed_at or saved[i].menu_refreshed_at < old
            or not any("addon" in x for x in saved[i].items)]
    for n, res_id in enumerate(todo[:RIVAL_READS]):
        if n:
            time.sleep(1.5)
        market_api.load_menu(m, res_id, place, force=True)
    return {**comparison(outlet, ours), "waiting": max(0, len(todo) - RIVAL_READS)}


def zomato_score(outlet) -> dict | None:
    """The latest score Zomato's partner dashboard gave this outlet, as collected."""
    z = ZomatoMenuScore.objects.filter(outlet=outlet).order_by("-day").first()
    return z and {"score": z.score, "area_top": z.area_top, "day": z.day.isoformat()}


def _row(r: MarketRestaurant, real: dict | None = None) -> dict:
    return {"name": r.name, "rating": r.rating, "real": real["score"] if real else None, "facts": menu_facts.facts(r.items)}


def comparison(outlet, ours: str | None) -> dict:
    """{us, rivals, missing}: this outlet and the competitors it tracks on Zomato, from the menus last read. Only counted facts are
    compared; the one score shown is Zomato's own for this outlet. missing is what competitors sell that we don't."""
    us = MarketRestaurant.objects.filter(platform="zomato", res_id=ours).first() if ours else None
    tracked = MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform="zomato").select_related("restaurant")
    return {"us": _row(us, zomato_score(outlet)) if us else None, "rivals": [_row(c.restaurant) for c in tracked],
            "missing": menu_facts.missing(us.items, [c.restaurant.items for c in tracked]) if us else []}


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
    compare = str(data.get("compare") or "") in ("1", "True", "true")
    if compare and m.code != "zomato":
        return Response({"detail": "The competitor comparison is for Zomato only."}, status=400)
    if request.method == "GET":
        ours = market_api.our_res_id(outlet, m)[0]
        if compare:
            return Response(comparison(outlet, ours))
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
        if compare:
            return Response(_read_rivals(outlet, m, ours, place))
        restaurant = market_api.load_menu(m, ours, place, force=True)
    except m.Error as e:
        return upstream_error(e, staff=True)
    return Response(report(outlet, m.code, restaurant))


@api_view(["GET"])
@permission_classes([IsStaff])
def menu_scores_xlsx(request):
    """Every mapped Zomato outlet's latest saved menu score (what the collector last fetched), as Excel. Outlets with no score yet still get a row."""
    import io

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Font

    latest = {}
    for m in ZomatoMenuScore.objects.order_by("-day"):
        latest.setdefault(m.outlet_id, m)
    outlets = (BrandOutlet.objects.filter(is_active=True, zomato__isnull=False).select_related("brand__client", "zomato")
               .order_by("brand__client__name", "brand__name", "outlet_name"))
    wb = Workbook()
    ws = wb.active
    ws.title = "Zomato menu scores"
    ws.append(["Client", "Brand", "Outlet", "Area", "Zomato ID", "Score (0-100)", "Top restaurants nearby", "Gap to top", "Collected on",
               "Zomato says updated", "What Zomato suggests"])
    for c in ws[1]:
        c.font = Font(bold=True)
    for o in outlets:
        m = latest.get(o.id)
        gap = m.area_top - m.score if m and m.area_top is not None else None
        ws.append([o.brand.client.name, o.brand.name, o.outlet_name, o.area, str(o.zomato_id), m.score if m else None, m.area_top if m else None, gap,
                   m.day if m else None, m.updated_text if m else "", "; ".join(x.get("title", "") for x in (m.opportunities or [])) if m else ""])
    for col, w in zip("ABCDEFGHIJK", (24, 24, 30, 20, 12, 12, 14, 10, 12, 24, 80)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        row[8].number_format = "dd mmm yyyy"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="zomato-menu-scores.xlsx"'
    return resp
