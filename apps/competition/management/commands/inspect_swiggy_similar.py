"""Look at Swiggy's "similar restaurants" flow: the same search the app runs when you tap a restaurant, once as it is today and once with isSimilarRxFlow=1.

    python manage.py inspect_swiggy_similar <outlet number or part of its name> ["restaurant name to type"] [--pick N]

Types the name (the dropdown), takes the Nth restaurant it names, and sends that restaurant's search twice at the outlet's saved Swiggy spot:
A) as the page does now (isSimilarRxFlow 0), B) with isSimilarRxFlow 1. Prints the restaurants of each (name, rating, delivery time, area), marks the ones
whose card mentions promotion, and says which restaurants only B has. Read-only: nothing is saved, and no session or token is printed."""
import json

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.competition import swiggy
from apps.competition.models import MarketSpot

URL = "https://disc.swiggy.com/api/v3/search/"


def maybe_ad(value) -> bool:
    """A card that mentions being promoted or sponsored (Swiggy writes its ads into the same widget)."""
    text = value.lower() if isinstance(value, str) else ""
    return any(w in text for w in ("promoted", "sponsored", "isad", "is_ad"))


def restaurants_of(raw: dict) -> list[dict]:
    """Every restaurant in an answer, in order, each with the widget kind it came in and whether that widget looks promoted."""
    rows, seen = [], set()
    for c in swiggy._cards(raw):
        if not isinstance(c.get("value"), str):
            continue
        kind = c["type_url"].rsplit(".", 1)[-1]
        found = [swiggy.parse_restaurant_card(c["value"])] if kind == "Restaurant" else swiggy.find_restaurants(c["value"])
        for r in found:
            if r and r.get("res_id") not in seen:
                seen.add(r["res_id"])
                rows.append({**r, "_kind": kind, "_ad": maybe_ad(c["value"])})
    return rows


class Command(BaseCommand):
    help = "Compare Swiggy's normal search for a tapped restaurant with its 'similar restaurants' flow (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("outlet", help="the outlet's number, or part of its name")
        parser.add_argument("query", nargs="?", default="", help="what to type (default: the outlet's brand name)")
        parser.add_argument("--pick", type=int, default=1, help="which restaurant of the dropdown to tap (default 1)")

    def handle(self, *args, outlet, query, pick, **opts):
        spots = MarketSpot.objects.filter(platform="swiggy").select_related("outlet__brand")
        spots = spots.filter(outlet_id=int(outlet)) if outlet.isdigit() else spots.filter(
            Q(outlet__outlet_name__icontains=outlet) | Q(outlet__brand__name__icontains=outlet) | Q(outlet__area__icontains=outlet))
        found = list(spots[:10])
        if len(found) != 1:
            raise CommandError("Pass the outlet's number: " + "; ".join(f"{x.outlet_id} {x.outlet.outlet_name}" for x in found) if found else "No outlet with a Swiggy location matches.")
        a = found[0]
        place = {**a.details, "lat": a.lat, "lng": a.lng, "city_id": a.city_id}
        query = query or a.outlet.brand.name
        self.stdout.write(f"Typing {query!r} at {a.outlet.outlet_name} ({a.lat}, {a.lng})")
        hints = [h for h in swiggy.suggest(place, query) if h.get("res_id") and (h.get("type") or "RESTAURANT").upper() == "RESTAURANT"]
        if not hints:
            raise CommandError("Swiggy's dropdown named no restaurant for that.")
        for i, h in enumerate(hints[:6], 1):
            self.stdout.write(f"  dropdown {i}: {h['name']}  (restaurant {h['res_id']}, brand {h.get('brand_id')})  {h.get('area') or ''}")
        h = hints[min(max(pick, 1), len(hints)) - 1]
        self.stdout.write(f"\nTapping {h['name']!r}")

        answers = {}
        for label, flag in (("A  isSimilarRxFlow=0 (as the page does now)", 0), ("B  isSimilarRxFlow=1", 1)):
            body = swiggy._search_body(h["name"], h.get("metadata") or None)
            body["isSimilarRxFlow"] = flag
            try:
                raw = swiggy.call("POST", URL, place["lat"], place["lng"], place.get("city_id", ""), place.get("city", ""),
                                  params={"lat": place["lat"], "lng": place["lng"]}, body=body)
            except swiggy.SwiggyAppError as e:
                self.stdout.write(f"\n{label}: failed: {e}")
                continue
            rows = restaurants_of(raw)
            answers[flag] = rows
            kinds = sorted({c["type_url"].rsplit(".", 1)[-1] for c in swiggy._cards(raw)})
            self.stdout.write(f"\n{label}: {len(rows)} restaurants. Widget kinds: {kinds}")
            for r in rows[:15]:
                self.stdout.write(f"   - {r['name']}  rating {r.get('rating')}  {r.get('delivery_time') or ''}  {r.get('area') or ''}  [{r['_kind']}{', promoted?' if r['_ad'] else ''}]")
        if 0 in answers and 1 in answers:
            only_b = [r["name"] for r in answers[1] if r["res_id"] not in {x["res_id"] for x in answers[0]}]
            self.stdout.write(f"\nOnly in B (the similar flow): {only_b[:15] or 'nothing, the two answers hold the same restaurants'}")
