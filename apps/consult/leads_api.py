"""Find new clients (staff only): restaurants of one cuisine around a place on Zomato, each with whether its menu needs work, to choose
whom to approach. The flag is our estimate for staff; a prospect is never shown it."""

import re
import time

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.competition import market_api
from apps.competition.errors import upstream_error
from apps.competition.markets import INDIA, MARKETS
from apps.competition.models import MarketRestaurant
from apps.outlets.models import BrandOutlet
from apps.outlets.staff_api import IsStaff

from . import menu, menu_facts, pitch

NEEDS_WORK = 75   # our score under this is flagged; on 274 outlets it caught 95 of the 99 Zomato scored under 70, and 3 in 4 flags were right
READS = 5         # menus read in one request, one at a time: more in a hurry gets the server blocked
FRESH = market_api.PROFILE_FRESH


def orders_number(text: str) -> int:
    """"43K+" -> 43000, for sorting. 0 when Zomato shows no total."""
    hit = re.match(r"\s*([\d.,]+)\s*(K|L|M|lakh|Cr)?", text or "", re.I)
    if not hit:
        return 0
    size = {"": 1, "k": 1_000, "l": 100_000, "lakh": 100_000, "m": 1_000_000, "cr": 10_000_000}
    return int(float(hit[1].replace(",", "")) * size[(hit[2] or "").lower()])


def lead(r: MarketRestaurant) -> dict:
    """One restaurant's row. flag is None when the menu is too short to judge."""
    facts = menu_facts.facts(r.items)
    scored = facts and menu.score(r.items, r.combos, "zomato")
    orders = (r.info or {}).get("orders_12m", "")
    gaps = []
    if facts:
        for key, label in (("addon", "add-ons"), ("photo", "a photo"), ("desc", "a description")):
            without = round(facts["dishes"] * (1 - facts[key]))
            if without:
                gaps.append(f"{without} without {label}")
    return {"res_id": r.res_id, "name": r.name, "rating": r.rating, "orders_12m": orders, "orders": orders_number(orders),
            "flag": None if not scored else "weak" if scored["score"] < NEEDS_WORK else "fine",
            "dishes": facts["dishes"] if facts else None, "price": facts["price"] if facts else None, "gaps": gaps}


def _clients(res_ids: list) -> set:
    return {str(x) for x in BrandOutlet.objects.filter(zomato_id__in=res_ids).values_list("zomato_id", flat=True)}


@api_view(["GET", "POST"])
@permission_classes([IsStaff])
def leads(request):
    """GET ?q=area: places to stand at. POST {pick, cuisine}: the restaurants the app lists there for that cuisine.
    POST {spot, res_ids}: read the next few of their menus and report them; the rest come back in `left`."""
    m = MARKETS["zomato"]
    if not m.configured():
        return Response({"detail": f"Reading menus from {m.name} isn't set up on this server."}, status=400)
    try:
        if request.method == "GET":
            q = str(request.query_params.get("q") or "").strip()
            return Response({"places": m.locations(q, *INDIA) if len(q) > 2 else []})
        data = request.data
        if data.get("res_ids"):
            spot = data.get("spot") or {}
            if not {"lat", "lng", "city_id"} <= spot.keys():
                return Response({"detail": "Pick the area again."}, status=400)
            return Response(_read(m, {k: spot.get(k) for k in m.SPOT_KEYS}, [str(i) for i in data["res_ids"]]))
        cuisine, pick = str(data.get("cuisine") or "").strip(), data.get("pick")
        if not cuisine or not isinstance(pick, dict) or "raw" not in pick:
            return Response({"detail": "Pick an area and type a cuisine."}, status=400)
        spot = m.confirm(pick)
        if not spot.get("serviceable"):
            return Response({"detail": "Zomato doesn't deliver there. Pick another place."}, status=400)
        _, found = m.ranked(spot, cuisine)
        clients = _clients([r["res_id"] for r in found])
        return Response({"spot": {k: spot.get(k) for k in m.SPOT_KEYS},
                         "restaurants": [{**{k: r[k] for k in ("res_id", "name", "rating", "distance_km")}, "client": r["res_id"] in clients} for r in found]})
    except m.Error as e:
        return upstream_error(e, staff=True)


RIVALS = 9  # restaurants set beside the prospect in a pitch report


@api_view(["POST"])
@permission_classes([IsStaff])
def pitch_report(request):
    """POST {spot, res_id, rivals: [ids]}: the PDF for one restaurant beside others nearby, from menus already read through `leads`."""
    m = MARKETS["zomato"]
    data = request.data
    res_id, spot = str(data.get("res_id") or ""), data.get("spot") or {}
    rivals = [str(i) for i in data.get("rivals") or [] if str(i) != res_id][:RIVALS]
    saved = {r.res_id: r for r in MarketRestaurant.objects.filter(platform=m.code, res_id__in=[res_id, *rivals])}
    if not res_id or not rivals:
        return Response({"detail": "Choose at least one restaurant to compare with."}, status=400)
    if any(i not in saved or not saved[i].items for i in [res_id, *rivals]):
        return Response({"detail": "Some menus haven't been read yet. Read them first."}, status=400)
    try:
        profile = m.profile({k: spot.get(k) for k in m.SPOT_KEYS}, res_id) if {"lat", "lng", "city_id"} <= spot.keys() else {}
    except m.Error:
        profile = {}  # the report only loses the cuisine, price and address lines
    res = HttpResponse(pitch.build(saved[res_id], [saved[i] for i in rivals], profile), content_type="application/pdf")
    name = re.sub(r"[^A-Za-z0-9]+", "-", saved[res_id].name).strip("-") or res_id
    res["Content-Disposition"] = f'attachment; filename="{name}-SocialSpork.pdf"'
    return res


def _read(m, spot: dict, res_ids: list) -> dict:
    """{rows, left, failed}. A menu read in the last week is not read again. A refusal from the app ends the batch and is passed on,
    so the page stops asking."""
    saved = {r.res_id: r for r in MarketRestaurant.objects.filter(platform=m.code, res_id__in=res_ids)}
    fresh = lambda r: (r and r.menu_refreshed_at and timezone.now() - r.menu_refreshed_at < FRESH
                       and "orders_12m" in (r.info or {}) and any("addon" in x for x in r.items))
    rows, failed, reads, done = [], [], 0, 0
    for res_id in res_ids:
        r = saved.get(res_id)
        if not fresh(r):
            if reads >= READS:
                break
            if reads:
                time.sleep(1.5)
            reads += 1
            try:
                r = market_api.load_menu(m, res_id, spot, force=True)
            except m.Error as e:
                if re.search(r"block|rejected|403|401", str(e), re.I):
                    raise
                failed.append(res_id)
                done += 1
                continue
        rows.append(lead(r))
        done += 1
    return {"rows": rows, "left": res_ids[done:], "failed": failed}
