"""Competition on the delivery apps (Zomato, Swiggy): stand where an outlet is in the app, find restaurants or dishes
around it, open any restaurant's menu and offers, and keep a few to compare with. Every view takes the platform from
the URL; markets.py does the app-specific part. The apps are only called on demand, never on a schedule."""

import json
import re
import uuid
from datetime import date, datetime, timedelta

from django.http import Http404
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.outlets.access import is_staff

from . import zomato
from .api import MAX_TRACKED, _outlet
from .markets import INDIA, MARKETS
from .models import MarketCompetitor, MarketRestaurant, MarketSnapshot, MarketSpot
from .errors import upstream_error

PROFILE_FRESH = timedelta(days=7)  # cuisines and hours of a listing rarely change
MENU_FRESH = timedelta(hours=6)  # only spares a second read when Compare follows straight after opening


def _market(platform):
    if platform not in MARKETS:
        raise Http404("Unknown platform")
    return MARKETS[platform]


def _error(e, request=None):
    return upstream_error(e, staff=bool(request is not None and is_staff(request.user)))


def _area(outlet, m):
    a = MarketSpot.objects.filter(outlet=outlet, platform=m.code).first()
    return a and {**a.details, "lat": a.lat, "lng": a.lng, "city_id": a.city_id}


def _spot(request, outlet, m):
    """Where to look from: a temporary spot the page passes (?spot= or body "spot", from peek) or the outlet's own."""
    raw = request.data.get("spot") if request.method == "POST" else request.query_params.get("spot")
    if raw:
        try:
            spot = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            raise ValidationError("That location isn't valid. Please pick it again.")
        if isinstance(spot, dict) and {"lat", "lng", "city_id"} <= spot.keys():
            return {k: spot.get(k) for k in m.SPOT_KEYS}
    return _area(outlet, m)


def _insights(r: MarketRestaurant) -> dict:
    """Worked out from the stored menu each time, so menus read before a new insight existed still get it."""
    return zomato.menu_insights({"items": r.items}) if r.items else (r.insights or {})


def _linked_elsewhere(outlet, m) -> set[str]:
    """Listing ids on this app that are already set up for another outlet of the brand: they are that outlet's listing, never this one's."""
    from apps.outlets.models import BrandOutlet
    return {str(m.linked_id(o)) for o in BrandOutlet.objects.filter(brand_id=outlet.brand_id).exclude(pk=outlet.pk) if m.linked_id(o)}


def our_res_id(outlet, m, find: bool = False) -> tuple[str | None, str]:
    """(res_id, how): the outlet's own listing on this app. 'linked' when set up under Brands & Outlets; otherwise 'found'
    by searching the brand's name from the outlet's spot (find=True looks it up once and keeps it), or 'picked' when
    someone chose it. (None, '') when there is none or it was marked as not us."""
    if m.linked_id(outlet):
        return str(m.linked_id(outlet)), "linked"
    a = MarketSpot.objects.filter(outlet=outlet, platform=m.code).first()
    if not a:
        return None, ""
    d = a.details or {}
    taken = _linked_elsewhere(outlet, m)
    if "our_res_id" in d:
        if d["our_res_id"] in taken and d.get("our_how", "found") == "found":  # a guess made from the brand name that turned out to be another outlet's listing
            return None, ""
        return d["our_res_id"] or None, d.get("our_how", "found") if d["our_res_id"] else ""
    if not find:
        return None, ""
    brand = set(outlet.brand.name.lower().split())
    try:
        names = m.names(_area(outlet, m), outlet.brand.name)
    except m.Error:
        return None, ""
    hit = next(((rid, n) for rid, n in names if brand <= set(n.lower().split()) and rid not in d.get("not_us", []) and rid not in taken), None)
    a.details = {**d, "our_res_id": hit[0] if hit else "", "our_name": hit[1] if hit else "", "our_how": "found"}
    a.save(update_fields=["details", "updated_at"])
    return (hit[0], "found") if hit else (None, "")


def _summary(r: MarketRestaurant, comp: MarketCompetitor | None = None, tracked: bool = False, staff: bool = False) -> dict:
    ins = _insights(r)
    info = r.info or {}
    return {"res_id": r.res_id, "name": r.name, "rating": r.rating, "votes": r.votes, "offers": r.offers,
            "items": ins.get("items"), "avg_price": ins.get("avg_price"), "veg_pct": ins.get("veg_pct"), "photo_pct": ins.get("photo_pct"),
            "out_of_stock": len(ins.get("out_of_stock") or []), "top_sellers": (ins.get("top_sellers") or [])[:3],
            "no_photo": len(ins.get("no_photo") or []), "no_desc": len(ins.get("no_desc") or []), "desc_pct": ins.get("desc_pct"),
            "cost_for_two": info.get("cost_for_two", ""), "cuisines": info.get("cuisines") or [],
            "menu_refreshed_at": r.menu_refreshed_at, "tracked": tracked,
            "orders_12m": info.get("orders_12m", "") if staff else "",  # staff only
            "distance_km": comp.distance_km if comp and comp.distance_km is not None else info.get("distance_km"),
            "delivery_time": (comp.delivery_time if comp and comp.delivery_time else "") or info.get("delivery_time", "")}


def load_menu(m, res_id: str, place: dict, name: str = "", force: bool = False) -> MarketRestaurant:
    """The restaurant with its menu no older than MENU_FRESH, read from the app when it is stale."""
    r = MarketRestaurant.objects.filter(platform=m.code, res_id=res_id).first()
    if r and not force and r.menu_refreshed_at and timezone.now() - r.menu_refreshed_at < MENU_FRESH:
        return r
    mn = m.menu(place, res_id)
    ins = zomato.menu_insights(mn)
    r, _ = MarketRestaurant.objects.update_or_create(platform=m.code, res_id=res_id, defaults={
        "name": mn["name"] or name or (r.name if r else res_id), "rating": mn["rating"], "votes": mn["votes"], "offers": mn["offers"],
        "combos": mn["combos"], "items": mn["items"], "insights": ins, "info": {**(r.info if r else {}), **(mn.get("info") or {})},
        "menu_refreshed_at": timezone.now()})
    MarketSnapshot.objects.update_or_create(restaurant=r, day=date.today(), defaults={
        "rating": r.rating, "votes": r.votes, "items": ins["items"], "out_of_stock": len(ins["out_of_stock"]),
        "avg_price": ins["avg_price"], "offers": r.offers})
    return r


def _save_area(outlet, m, d: dict, pick: dict | None = None) -> MarketSpot:
    pick = pick or {}
    keep = {k: v for k, v in (MarketSpot.objects.filter(outlet=outlet, platform=m.code).values_list("details", flat=True).first() or {}).items()
            if k in ("our_res_id", "our_name", "our_how", "not_us")}
    a, _ = MarketSpot.objects.update_or_create(outlet=outlet, platform=m.code, defaults={
        "title": d.get("title") or pick.get("title", ""), "address": d.get("address") or pick.get("address", ""),
        "lat": d["lat"], "lng": d["lng"], "city_id": str(d.get("city_id") or ""), "details": {**d, **keep}})
    return a


def _auto_area(outlet, m) -> MarketSpot | None:
    """Stand the outlet in the app at its Google pin, or failing that at the first match for its area and city.
    None when neither works; the page then asks for the spot."""
    gp = getattr(getattr(outlet, "google_place", None), "place", None)
    try:
        if gp and gp.lat is not None:
            d = m.spot_from_pin(gp.lat, gp.lng, gp.name, gp.address)
        else:
            q = " ".join(filter(None, [outlet.area or outlet.outlet_name, outlet.city]))
            found = m.locations(q, *INDIA) if q else []
            if not found:
                return None
            d = m.confirm(found[0]["pick"])
            d = {**d, "title": d.get("title") or found[0]["title"], "address": d.get("address") or found[0]["address"]}
    except m.Error:
        return None
    return _save_area(outlet, m, d) if d.get("serviceable") else None


@api_view(["GET"])
def overview(request, brand_id, outlet_id, platform):
    """The outlet's spot (set from its Google pin the first time), its own listing and its competitors on this app."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    a = MarketSpot.objects.filter(outlet=outlet, platform=m.code).first()
    if not a and m.configured():
        a = _auto_area(outlet, m)
    comps = MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code).select_related("restaurant").order_by("-restaurant__rating")
    ours, how = our_res_id(outlet, m, find=bool(a))
    if a:
        a.refresh_from_db()  # the lookup may have just stored what it found
    us = MarketRestaurant.objects.filter(platform=m.code, res_id=ours).first() if ours else None
    return Response({"platform": m.code, "platform_name": m.name, "configured": m.configured(), "max_tracked": MAX_TRACKED,
                     "our_res_id": ours, "our_how": how, "our_name": us.name if us else ((a.details or {}).get("our_name") if a else ""),
                     "area": {"title": a.title, "address": a.address} if a else None,
                     "us": _summary(us, staff=is_staff(request.user)) if us else None,
                     "competitors": [_summary(c.restaurant, c, True, staff=is_staff(request.user)) for c in comps]})


def _fresh(stamp) -> bool:
    try:
        return timezone.now() - datetime.fromisoformat(stamp) < PROFILE_FRESH
    except (TypeError, ValueError):
        return False


def _profile_json(r: MarketRestaurant) -> dict:
    i = r.info or {}
    return {"res_id": r.res_id, "name": r.name, "cuisines": i.get("cuisines") or [], "cost_text": i.get("cost_text") or i.get("cost_for_two", ""),
            "address": i.get("address", ""), "open_text": i.get("open_text", ""), "timings": i.get("timings") or []}


@api_view(["GET"])
def cuisines(request, brand_id, outlet_id, platform):
    """The outlet's own cuisines (and price, address, opening hours), read once from Zomato's restaurant info page and kept
    for a week. A cuisine is the outlet's, not a platform's, so the Swiggy page shows the same buttons; each one runs that
    platform's normal search for the cuisine."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    src = MARKETS["zomato"] if m.code != "zomato" and MARKETS["zomato"].configured() else m  # where the cuisines are read
    place = _spot(request, outlet, m) if src is m else (_area(outlet, src) or (_auto_area(outlet, src) and _area(outlet, src)))
    if not place:
        return Response({"detail": f"Set the outlet's {src.name} location first."}, status=400)
    ours, borrowed = our_res_id(outlet, src, find=True)[0], ""
    if not ours:
        # the cuisines belong to the brand, not to one outlet: read them from another outlet of the brand that has this listing
        from apps.outlets.models import BrandOutlet
        sib = next((o for o in BrandOutlet.objects.filter(brand_id=outlet.brand_id, is_active=True).exclude(pk=outlet.pk) if src.linked_id(o)), None)
        if sib:
            ours, borrowed = str(src.linked_id(sib)), sib.outlet_name
    if not ours:
        return Response({"res_id": None, "cuisines": [], "detail": f"We couldn't read this brand's cuisines: none of its outlets has a {src.name} listing linked."})
    r = MarketRestaurant.objects.filter(platform=src.code, res_id=ours).first()
    info = (r.info or {}) if r else {}
    if info.get("cuisines") and (not hasattr(src, "profile") or _fresh(info.get("profile_at"))):
        return Response({**_profile_json(r), "from_outlet": borrowed, "source": src.name})
    try:
        if hasattr(src, "profile"):
            p = src.profile(place, ours)
            r, _ = MarketRestaurant.objects.get_or_create(platform=src.code, res_id=ours, defaults={"name": p["name"] or ours})
            r.info = {**(r.info or {}), "cuisines": p["cuisines"], "cost_text": p["cost_text"], "address": p["address"],
                      "open_text": p["open_text"], "timings": p["timings"], "profile_at": timezone.now().isoformat()}
            r.save(update_fields=["info"])
        else:  # the app has no light info call: the menu read carries the cuisines
            r = load_menu(src, ours, place)
    except src.Error as e:
        if r and (r.info or {}).get("cuisines"):  # the app is unreachable: what we kept is better than nothing
            return Response({**_profile_json(r), "from_outlet": borrowed, "source": src.name})
        return _error(e, request)
    return Response({**_profile_json(r), "from_outlet": borrowed, "source": src.name})


def _short_address(address: str) -> str:
    """'Shop 4, Road 36, Jubilee Hills, Hyderabad' -> 'Jubilee Hills, Hyderabad': the last two parts say where it is."""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    return ", ".join(parts[-2:]) if len(parts) >= 3 else ", ".join(parts)


def _add_areas(m, place, rows) -> None:
    """Zomato's search cards carry no area. A restaurant's address comes from its info page (one call each), so what was read before is reused, and
    the rest are read now, side by side, and kept for next time. A restaurant whose page doesn't answer is simply shown without an area."""
    from concurrent.futures import ThreadPoolExecutor
    saved = {r.res_id: r for r in MarketRestaurant.objects.filter(platform=m.code, res_id__in=[x["res_id"] for x in rows])}
    for row in rows:
        kept = saved.get(row["res_id"])
        if not row.get("area") and kept and (kept.info or {}).get("address"):
            row["area"] = _short_address(kept.info["address"])
    todo = [row for row in rows if not row.get("area")]
    if not todo:
        return

    def read(row):
        try:
            return row, m.profile(place, row["res_id"])
        except m.Error:
            return row, None
    with ThreadPoolExecutor(max_workers=5) as pool:
        got = list(pool.map(read, todo))
    for row, p in got:
        if not p or not p.get("address"):
            continue
        r = saved.get(row["res_id"]) or MarketRestaurant.objects.get_or_create(platform=m.code, res_id=row["res_id"], defaults={"name": row["name"]})[0]
        r.info = {**(r.info or {}), "cuisines": p["cuisines"], "cost_text": p["cost_text"], "address": p["address"],
                  "open_text": p["open_text"], "timings": p["timings"], "profile_at": timezone.now().isoformat()}
        r.save(update_fields=["info"])
        row["area"] = _short_address(p["address"])


_PRICE = re.compile(r"₹\s*([\d,]+)")
SIMILAR_PRICE = (0.6, 1.7)  # a competitor costing between 60% and 170% of this outlet's price counts as similarly priced


def price_number(text) -> int | None:
    """The price for ONE person: '₹650 for one' -> 650; '₹1,200 for two' -> 600 (a listing may say either, and the two must be compared like for like);
    None when there is no price."""
    m = _PRICE.search(text or "")
    if not m:
        return None
    n = int(m.group(1).replace(",", ""))
    return round(n / 2) if re.search(r"for\s+two", text, re.I) else n


def _add_costs(m, place, rows, max_reads: int | None = None, budget: float | None = None) -> None:
    """Sets cost_text, cost and own_cuisines (the restaurant's own cuisine tags) on each row from its info page (one call each, side by side).
    What was read before is reused for a week; a restaurant whose page doesn't answer simply has neither, and is neither favoured nor held back for it.
    max_reads: read at most this many pages now, in the rows' order (the rest wait for a later visit); budget: stop waiting after this many seconds."""
    from concurrent.futures import ThreadPoolExecutor
    saved = {r.res_id: r for r in MarketRestaurant.objects.filter(platform=m.code, res_id__in=[x["res_id"] for x in rows])}
    todo = []
    for row in rows:
        info = (saved[row["res_id"]].info or {}) if row["res_id"] in saved else {}
        if (info.get("cost_text") or info.get("cuisines")) and _fresh(info.get("profile_at")):
            row["cost_text"], row["cost"] = info.get("cost_text", ""), price_number(info.get("cost_text"))
            row["own_cuisines"] = info.get("cuisines") or []
        else:
            todo.append(row)
    if not todo or not hasattr(m, "profile"):
        return
    todo = todo[:max_reads] if max_reads is not None else todo

    def read(row):
        try:
            return row, m.profile(place, row["res_id"])
        except m.Error:
            return row, None
    from concurrent.futures import wait
    pool = ThreadPoolExecutor(max_workers=5)
    futures = [pool.submit(read, row) for row in todo]
    done, _ = wait(futures, timeout=budget)
    pool.shutdown(wait=False, cancel_futures=True)  # pages still loading after the budget are left; the page doesn't wait for them
    got = [f.result() for f in futures if f in done]
    for row, p in got:
        if not p:
            continue
        r = saved.get(row["res_id"]) or MarketRestaurant.objects.get_or_create(platform=m.code, res_id=row["res_id"], defaults={"name": row["name"]})[0]
        r.info = {**(r.info or {}), "cuisines": p["cuisines"], "cost_text": p["cost_text"], "address": p["address"],
                  "open_text": p["open_text"], "timings": p["timings"], "profile_at": timezone.now().isoformat()}
        r.save(update_fields=["info"])
        row["cost_text"], row["cost"] = p["cost_text"], price_number(p["cost_text"])
        row["own_cuisines"] = p.get("cuisines") or []


SEARCH_SHOWN = 10  # restaurants a search shows at a time, on either app
MORE_KEPT = 30 * 60  # seconds "Show more" can carry on from a search
NEARBY_KM = 5  # a competitor farther than this is only suggested when too few are closer
SUGGEST_POOL = 20  # restaurants whose own cuisine tags are checked before suggesting; read once, kept a week
SUGGEST_READS = 8  # info pages read per visit at most, the best candidates first; the rest are read on later visits
SUGGEST_BUDGET = 12  # seconds the suggestions wait for those pages
RANK_FRESH = 30 * 60  # seconds a cuisine's ranking is kept (half an hour: ad slots move through the day), so reopening the page does not search again


def _ranked_checked(m, outlet, place, tag):
    """(total, [restaurants in the app's order], checked_at): one cuisine at the outlet's spot, kept for RANK_FRESH seconds so reopening
    the page doesn't search again. checked_at is when the app was actually asked."""
    from django.core.cache import cache
    from django.utils import timezone
    key = f"ranked:{m.code}:{outlet.id}:{place.get('lat')}:{place.get('lng')}:{tag}"
    hit = cache.get(key)
    if hit is None or len(hit) < 3:
        total, found = m.ranked(place, tag)
        hit = (total, found, timezone.now())
        cache.set(key, hit, RANK_FRESH)
    return hit


def _ranked_cached(m, outlet, place, tag):
    """(total, [restaurants in the app's order]). Shared by the rank table and the suggested competitors."""
    return _ranked_checked(m, outlet, place, tag)[:2]


# Tags that mean the same thing, so a café tagged "Cafe" still matches one tagged "Coffee". Only true synonyms: Beverages, Juices or Tea are
# kept apart, so a juice bar or a thali place that also sells tea is not taken for a café.
CUISINE_SAME = [{"coffee", "cafe", "café"}, {"shake", "shakes", "milkshake", "milkshakes"}, {"juices", "juice"}, {"desserts", "dessert"},
                {"ice cream", "ice creams"}, {"bakery", "bakery items"}, {"pizza", "pizzas"}, {"burger", "burgers"}, {"momos", "momo"},
                {"rolls", "roll", "rolls & wraps", "wraps"}, {"sandwich", "sandwiches"}, {"biryani", "biryanis"}]
_SAME = {t: min(group) for group in CUISINE_SAME for t in group}


def cuisine_key(tag: str) -> str:
    t = " ".join((tag or "").lower().split())
    return _SAME.get(t, t)


def shares_cuisine(ours, theirs) -> bool:
    """Whether two cuisine tag lists have a tag in common, synonyms counted as the same tag."""
    return bool({cuisine_key(t) for t in ours or []} & {cuisine_key(t) for t in theirs or []})


def pick_suggestions(found_by_tag: dict, ours: str | None, tracked: set, limit: int = 4, ads: bool | None = None,
                     cost_of: dict | None = None, our_cost: int | None = None, cuisines_of: dict | None = None,
                     our_cuisines: list | None = None) -> list[dict]:
    """The nearby restaurants most like this outlet: those within a few km first, and among them the ones that show up for the most of
    its cuisines, then the closest, then the ones the app lists first. `found_by_tag` is {cuisine: [restaurant, ...]} in the app's own order. Skips the outlet itself, ones
    already tracked and ads without a name.
    ads=None keeps everything; ads=False only restaurants that appear organically in at least one list (flagged also_ad when they pay for a slot in another);
    ads=True only the ones that show up purely as ads, that is, who is paying for visibility on this food.
    cost_of {res_id: price} with our_cost: one whose price is far from ours (outside SIMILAR_PRICE) comes after the similarly priced; unknown prices are neutral.
    cuisines_of {res_id: [its own cuisine tags], or None when they couldn't be read} with our_cuisines: only restaurants that were checked are kept,
    and of those only ones sharing a cuisine tag with ours (shares_cuisine), or whose tags couldn't be read yet, which come after the checked matches. An app's list for a cuisine includes
    anywhere that sells the item (a momo shop with coffee on its menu is in the Coffee list), so the list alone doesn't say it is the same kind of place."""
    seen: dict[str, dict] = {}
    for tag, found in found_by_tag.items():
        for pos, r in enumerate(found, start=1):
            rid = r.get("res_id")
            if not rid or rid == ours or rid in tracked or not r.get("name"):
                continue
            c = seen.setdefault(rid, {**{k: r.get(k) for k in ("res_id", "name", "rating", "distance_km", "delivery_time", "offer")}, "cuisines": [], "best_rank": pos,
                                      "ad_hits": 0, "organic_hits": 0})
            c["cuisines"].append(tag)
            c["best_rank"] = min(c["best_rank"], pos)
            c["ad_hits" if r.get("is_ad") else "organic_hits"] += 1
    good = [c for c in seen.values() if c["rating"] is None or c["rating"] >= 3.0]
    if cuisines_of is not None and our_cuisines:
        good = [c for c in good if c["res_id"] in cuisines_of and (cuisines_of[c["res_id"]] is None or shares_cuisine(our_cuisines, cuisines_of[c["res_id"]]))]
    for c in good:
        c["own_cuisines"] = ((cuisines_of or {}).get(c["res_id"]) or [])[:3]
    for c in good:
        c["is_ad"] = c["organic_hits"] == 0 and c["ad_hits"] > 0
        c["also_ad"] = c["organic_hits"] > 0 and c["ad_hits"] > 0
        del c["ad_hits"], c["organic_hits"]
    if ads is not None:
        good = [c for c in good if c["is_ad"] == ads]
    def off_price(c) -> bool:
        price = (cost_of or {}).get(c["res_id"])
        return bool(our_cost and price and not SIMILAR_PRICE[0] <= price / our_cost <= SIMILAR_PRICE[1])
    unchecked = lambda c: cuisines_of is not None and cuisines_of.get(c["res_id"]) is None  # tags not read yet: only after the checked matches
    good.sort(key=lambda c: (unchecked(c), c["distance_km"] is not None and c["distance_km"] > NEARBY_KM, off_price(c), -len(c["cuisines"]),
                            c["distance_km"] if c["distance_km"] is not None else 99, c["best_rank"]))
    return good[:limit]


def _words(text: str) -> set:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def pick_swiggy_suggestions(rows: list, brand: str, tracked: set, ours: str | None = None, limit: int = 4) -> tuple[list, dict]:
    """Competitors from Swiggy's own results for the tapped brand (rows in the app's order). Leaves out the brand's own branches (a name holding every word of
    the brand), ones already tracked or linked elsewhere, poorly rated ones and ones farther than NEARBY_KM (when the card says how far); a place sharing none of our
    cuisines is left out when both sides list cuisines; a price far from ours comes after the similarly priced; otherwise Swiggy's order is kept.
    Returns (picks, {"our_cuisines": [...], "our_cost_text": "..."}), what ours looks like from the branches it found."""
    brand_words = _words(brand)
    own = [r for r in rows if brand_words and brand_words <= _words(r["name"])]
    our_cuisines = sorted({c for r in own for c in (r.get("cuisines") or [])})
    ours_row = next((r for r in own if r["res_id"] == ours), None) or (own[0] if own else None)
    our_cost_text = (ours_row or {}).get("cost_for_two", "")
    our_cost = price_number(our_cost_text)
    mine = {cuisine_key(c) for c in our_cuisines}
    picks = []
    for pos, r in enumerate(rows):
        if r in own or r["res_id"] == ours or r["res_id"] in tracked or not r.get("name"):
            continue
        if r.get("rating") is not None and r["rating"] < 3.0:
            continue
        if r.get("distance_km") is not None and r["distance_km"] > NEARBY_KM:
            continue
        theirs = {cuisine_key(c) for c in (r.get("cuisines") or [])}
        if mine and theirs and not mine & theirs:
            continue
        price = price_number(r.get("cost_for_two"))
        off = bool(our_cost and price and not SIMILAR_PRICE[0] <= price / our_cost <= SIMILAR_PRICE[1])
        picks.append((off, pos, {"res_id": r["res_id"], "name": r["name"], "rating": r.get("rating"), "distance_km": r.get("distance_km"),
                                 "delivery_time": r.get("delivery_time", ""), "offer": "", "cuisines": (r.get("cuisines") or [])[:3],
                                 "cost_text": r.get("cost_for_two", ""), "is_ad": False, "also_ad": False}))
    picks.sort(key=lambda t: (t[0], t[1]))
    return [p[2] for p in picks[:limit]], {"our_cuisines": our_cuisines, "our_cost_text": our_cost_text}


@api_view(["GET"])
def suggested(request, brand_id, outlet_id, platform):
    """3-4 nearby restaurants that serve the same food as this outlet (Zomato only), to compare against in one click."""
    m = _market(platform)
    if not hasattr(m, "ranked") and not hasattr(m, "similar"):
        return Response({"detail": f"Suggestions aren't available on {m.name} yet.", "suggestions": []})
    outlet = _outlet(request, brand_id, outlet_id)
    place = _spot(request, outlet, m)
    if not place:
        return Response({"detail": f"Set the outlet's {m.name} location first.", "suggestions": []}, status=400)
    if not hasattr(m, "ranked"):  # Swiggy: no cuisine lists, so the places it lists with the brand when its name is tapped
        from django.core.cache import cache
        key = f"similar:{m.code}:{outlet.id}:{place.get('lat')}:{place.get('lng')}"
        rows = cache.get(key)
        if rows is None:
            try:
                rows = m.similar(place, outlet.brand.name)
            except m.Error as e:
                return _error(e, request)
            cache.set(key, rows, RANK_FRESH)
        tracked = set(MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code).values_list("restaurant__res_id", flat=True)) | _linked_elsewhere(outlet, m)
        picks, ours_info = pick_swiggy_suggestions(rows, outlet.brand.name, tracked, our_res_id(outlet, m)[0])
        if not picks:
            return Response({"detail": "Swiggy didn't list other restaurants with this brand here.", "suggestions": []})
        return Response({"suggestions": picks, "advertisers": [], "cuisines": ours_info["our_cuisines"], "our_cost_text": ours_info["our_cost_text"], "source": "similar"})
    ours = our_res_id(outlet, m, find=True)[0]
    r = MarketRestaurant.objects.filter(platform=m.code, res_id=ours).first() if ours else None
    tags = ((r.info or {}).get("cuisines") if r else None) or []
    our_cost = price_number((r.info or {}).get("cost_text")) if r else None
    if not tags and not ours:
        # the cuisines belong to the brand: use what was read for another outlet of the brand that has a listing (the cuisine buttons already do)
        from apps.outlets.models import BrandOutlet
        for sib in BrandOutlet.objects.filter(brand_id=outlet.brand_id, is_active=True).exclude(pk=outlet.pk):
            sid = m.linked_id(sib)
            kept = MarketRestaurant.objects.filter(platform=m.code, res_id=str(sid)).first() if sid else None
            if kept and (kept.info or {}).get("cuisines"):
                tags = kept.info["cuisines"]
                our_cost = price_number((kept.info or {}).get("cost_text"))
                break
    if not tags:
        return Response({"detail": "Open the cuisine tags first so we know them.", "suggestions": []})
    tracked = set(MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code).values_list("restaurant__res_id", flat=True)) | _linked_elsewhere(outlet, m)
    found_by_tag = {}
    for tag in tags:
        try:
            found_by_tag[tag] = _ranked_cached(m, outlet, place, tag)[1]
        except m.Error as e:
            return _error(e, request)
    # The pool is the best SUGGEST_POOL by the usual order. Each one's info page (kept for a week) gives its own cuisine tags and price: the
    # final picks keep only places sharing a cuisine tag with ours, and put the similarly priced first.
    pool = pick_suggestions(found_by_tag, ours, tracked, limit=SUGGEST_POOL)
    try:
        _add_costs(m, place, pool, max_reads=SUGGEST_READS, budget=SUGGEST_BUDGET)
        cuisines_of = {c["res_id"]: c.get("own_cuisines") or None for c in pool}  # None: its tags couldn't be read, so it isn't held back
    except Exception:  # noqa: BLE001  the check is a refinement: never cost the page its competitors
        cuisines_of = None
    cost_of = {c["res_id"]: c.get("cost") for c in pool if c.get("cost")} if our_cost else {}
    cost_text = {c["res_id"]: c.get("cost_text", "") for c in pool}
    picks = {"suggestions": pick_suggestions(found_by_tag, ours, tracked, ads=False, cost_of=cost_of, our_cost=our_cost, cuisines_of=cuisines_of, our_cuisines=tags),
             "advertisers": pick_suggestions(found_by_tag, ours, tracked, ads=True, cost_of=cost_of, our_cost=our_cost, cuisines_of=cuisines_of, our_cuisines=tags)}
    for group in picks.values():
        for c in group:
            c["cost_text"] = cost_text.get(c["res_id"], "")
    return Response({**picks, "cuisines": tags, "our_cost_text": (r.info or {}).get("cost_text", "") if r else ""})


@api_view(["POST"])
def locations(request, brand_id, outlet_id, platform):
    """{q}: the app's own address search, from near the outlet when we know where it is."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    q = (request.data.get("q") or "").strip()
    if not q:
        return Response({"detail": "Type an area or address."}, status=400)
    gp = getattr(getattr(outlet, "google_place", None), "place", None)
    near = _area(outlet, m) or (gp and gp.lat is not None and {"lat": gp.lat, "lng": gp.lng}) or {"lat": INDIA[0], "lng": INDIA[1]}
    try:
        return Response(m.locations(q, near["lat"], near["lng"]))
    except m.Error as e:
        return _error(e, request)


def _confirm(m, request):
    pick = request.data.get("pick") or {}
    if not (pick.get("pick") or pick):
        return None, Response({"detail": "Pick a location from the search."}, status=400)
    try:
        d = m.confirm(pick.get("pick") or pick)
    except m.Error as e:
        return None, _error(e, request)
    if not d.get("serviceable"):
        return None, Response({"detail": f"{m.name} doesn't deliver to that spot. Pick another."}, status=400)
    return {**d, "title": d.get("title") or pick.get("title", ""), "address": d.get("address") or pick.get("address", "")}, None


@api_view(["POST"])
def set_area(request, brand_id, outlet_id, platform):
    """{pick}: one of the locations results; confirmed with the app and kept as the outlet's spot."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id, edit=True)
    d, bad = _confirm(m, request)
    if bad:
        return bad
    a = _save_area(outlet, m, d)
    return Response({"title": a.title, "address": a.address})


@api_view(["POST"])
def peek(request, brand_id, outlet_id, platform):
    """{pick}: a spot to look from for a while, not saved. The page sends it back as `spot` with searches and menus;
    tracked competitors, the outlet's own row and exports stay on the outlet's spot."""
    m = _market(platform)
    _outlet(request, brand_id, outlet_id)
    d, bad = _confirm(m, request)
    if bad:
        return bad
    return Response({"title": d["title"], "address": d["address"], "spot": {k: d.get(k) for k in m.SPOT_KEYS}})


def _search_rows(m, outlet, place, found) -> list[dict]:
    """The first SEARCH_SHOWN of a search's restaurants as the page shows them: marked if compared already or ours, with areas filled in."""
    tracked = set(MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code).values_list("restaurant__res_id", flat=True))
    ours = our_res_id(outlet, m)[0]
    rows = []
    saved = {c.restaurant.res_id: c for c in MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code, restaurant__res_id__in=[r["res_id"] for r in found if r["res_id"]]).select_related("restaurant")}
    for r in found:
        if r["res_id"] and r["res_id"] not in {x["res_id"] for x in rows}:
            c = saved.get(r["res_id"])
            if c:
                # a restaurant already being compared: the rating the customer app shows (the search's) is kept on it, so the table agrees, and what the
                # search does not give (distance, area) comes from what was saved about it
                info = c.restaurant.info or {}
                if (r.get("rating") and r["rating"] != c.restaurant.rating) or (r.get("votes") and r["votes"] != c.restaurant.votes):
                    c.restaurant.rating = r.get("rating") or c.restaurant.rating
                    c.restaurant.votes = r.get("votes") or c.restaurant.votes
                    c.restaurant.save(update_fields=["rating", "votes"])
                if r.get("distance_km") is not None and (c.distance_km != r["distance_km"] or (r.get("delivery_time") and c.delivery_time != r["delivery_time"])):
                    c.distance_km, c.delivery_time = r["distance_km"], r.get("delivery_time") or c.delivery_time
                    c.save(update_fields=["distance_km", "delivery_time"])
                r = {**r, "distance_km": r["distance_km"] if r.get("distance_km") is not None else (c.distance_km if c.distance_km is not None else info.get("distance_km")),
                     "area": r.get("area") or info.get("area") or info.get("address", ""),
                     "cuisines": r.get("cuisines") or info.get("cuisines") or [], "cost_for_two": r.get("cost_for_two") or info.get("cost_for_two", "")}
            rows.append({**r, "tracked": r["res_id"] in tracked, "is_us": r["res_id"] == ours})
    shown = rows[:SEARCH_SHOWN]
    if hasattr(m, "profile"):
        _add_areas(m, place, shown)
    return shown


def _keep_more(m, outlet, place, cursor) -> str | None:
    """A token "Show more" sends back to carry on a search; None when there is nothing more. Each batch gets its own token, so one that
    failed can be asked for again."""
    from django.core.cache import cache
    if not cursor:
        return None
    token = uuid.uuid4().hex
    cache.set(f"search-more:{token}", {"platform": m.code, "outlet": outlet.id, "place": place, "cursor": cursor}, MORE_KEPT)
    return token


def _search_more(m, outlet, token, request):
    from django.core.cache import cache
    kept = cache.get(f"search-more:{token}")
    if not kept or kept["platform"] != m.code or kept["outlet"] != outlet.id or not hasattr(m, "more"):
        return Response({"results": [], "more": None, "expired": True})
    try:
        found, cursor = m.more(kept["place"], kept["cursor"])
    except m.Error as e:
        return _error(e, request)
    return Response({"results": _search_rows(m, outlet, kept["place"], found), "more": _keep_more(m, outlet, kept["place"], cursor)})


@api_view(["POST"])
def search(request, brand_id, outlet_id, platform):
    """{q}: a restaurant name gives those restaurants; a dish or cuisine gives what the app lists for it here.
    {more}: the token of an earlier answer gives the restaurants after it (Zomato only)."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    if request.data.get("more"):
        return _search_more(m, outlet, str(request.data["more"]), request)
    place = _spot(request, outlet, m)
    if not place:
        return Response({"detail": f"Set the outlet's {m.name} location first."}, status=400)
    q = (request.data.get("q") or "").strip()
    if not q:
        return Response({"detail": "Type a restaurant, dish or cuisine."}, status=400)
    after = {}
    try:
        kind = request.data.get("kind") if request.data.get("kind") in ("restaurant", "dish", "cuisine") else None
        query, total, found = m.search(place, q, kind, **({"after": after} if hasattr(m, "more") else {}))
    except m.Error as e:
        return _error(e, request)
    return Response({"query": query, "total": total, "results": _search_rows(m, outlet, place, found), "more": _keep_more(m, outlet, place, after)})


@api_view(["GET"])
def restaurant(request, brand_id, outlet_id, platform, res_id):
    """A restaurant's menu, offers, combos and best sellers, read fresh every time it is opened or refreshed."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id)
    place = _spot(request, outlet, m)
    if not place:
        return Response({"detail": f"Set the outlet's {m.name} location first."}, status=400)
    try:
        r = load_menu(m, res_id, place, force=True)
    except m.Error as e:
        return _error(e, request)
    comp = MarketCompetitor.objects.filter(outlet=outlet, restaurant=r).first()
    ours = our_res_id(outlet, m, find=True)[0]
    return Response({**_summary(r, comp, bool(comp), staff=is_staff(request.user)), "combos": r.combos, "insights": _insights(r), "is_us": res_id == ours, "has_us": bool(ours),
                     "items": sorted(r.items, key=lambda i: (i["category"], -(i.get("popularity") or i.get("reorder_score") or 0)))})


OUTLETS_FRESH = 24 * 3600  # a brand's outlets rarely change; this also keeps Zomato from being asked twice


@api_view(["GET"])
def restaurant_outlets(request, brand_id, outlet_id, platform, res_id):
    """Every outlet of the brand a restaurant belongs to, with each one's area, rating and whether it delivers to this outlet's spot.
    SocialSpork staff only for now. Kept a day; ?refresh=1 reads it again."""
    if not is_staff(request.user):
        return Response({"detail": "Not available."}, status=403)
    m = _market(platform)
    if not hasattr(m, "chain_outlets"):
        return Response({"detail": f"Listing all outlets isn't available on {m.name} yet.", "outlets": []})
    outlet = _outlet(request, brand_id, outlet_id)
    place = _spot(request, outlet, m)
    if not place:
        return Response({"detail": f"Set the outlet's {m.name} location first."}, status=400)
    from django.core.cache import cache
    key = f"chain_outlets:{m.code}:{res_id}:{place.get('lat')}:{place.get('lng')}"
    got = None if request.query_params.get("refresh") else cache.get(key)
    if got is None:
        try:
            got = m.chain_outlets(place, res_id)
        except m.Error as e:
            return _error(e, request)
        got["read_at"] = timezone.now().isoformat(timespec="seconds")
        cache.set(key, got, OUTLETS_FRESH)
    return Response(got)


@api_view(["POST"])
def track(request, brand_id, outlet_id, platform):
    """{res_id, tracked, distance_km?, delivery_time?}: start or stop comparing with a restaurant on this app."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id, edit=True)
    res_id, on = str(request.data.get("res_id") or ""), bool(request.data.get("tracked", True))
    if not res_id:
        return Response({"detail": "res_id is required"}, status=400)
    mine = MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code)
    if not on:
        mine.filter(restaurant__res_id=res_id).delete()
        return Response({"tracked": False})
    if mine.exclude(restaurant__res_id=res_id).count() >= MAX_TRACKED:
        return Response({"detail": f"You can compare up to {MAX_TRACKED} {m.name} restaurants per outlet. Remove one first."}, status=400)
    place = _spot(request, outlet, m)  # the spot the search was run from, so what was found can be opened
    if not place:
        return Response({"detail": f"Set the outlet's {m.name} location first."}, status=400)
    try:
        r = load_menu(m, res_id, place, request.data.get("name", ""))
    except m.Error as e:
        return _error(e, request)
    MarketCompetitor.objects.update_or_create(outlet=outlet, restaurant=r, defaults={
        "distance_km": request.data.get("distance_km"), "delivery_time": request.data.get("delivery_time") or ""})
    return Response({"tracked": True})


@api_view(["POST"])
def set_us(request, brand_id, outlet_id, platform):
    """{res_id}: this restaurant is the outlet itself; {res_id: null}: what was found is not us.
    Only for outlets not linked to this app under Brands & Outlets, where the link itself lives."""
    m = _market(platform)
    outlet = _outlet(request, brand_id, outlet_id, edit=True)
    if m.linked_id(outlet):
        return Response({"detail": f"This outlet is linked to its {m.name} listing under Brands & Outlets. Change it there."}, status=400)
    a = MarketSpot.objects.filter(outlet=outlet, platform=m.code).first()
    if not a:
        return Response({"detail": f"Set the outlet's {m.name} location first."}, status=400)
    d = a.details or {}
    rid = request.data.get("res_id")
    if rid:
        MarketCompetitor.objects.filter(outlet=outlet, restaurant__platform=m.code, restaurant__res_id=str(rid)).delete()
        d = {**d, "our_res_id": str(rid), "our_how": "picked"}
    else:
        d = {**d, "our_res_id": "", "not_us": list({*d.get("not_us", []), *([d["our_res_id"]] if d.get("our_res_id") else [])})}
    a.details = d
    a.save(update_fields=["details", "updated_at"])
    return Response({"our_res_id": d["our_res_id"] or None})
