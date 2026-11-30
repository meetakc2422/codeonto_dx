"""Look at what Zomato's search returns for a restaurant's own name: is there a "similar options" list?

    python manage.py inspect_zomato_similar <outlet number or part of its name> ["restaurant name to search"]

Runs the same search the competition page runs, at the outlet's saved spot, and prints the SHAPE of the answer: each block's type and title, and the
restaurants inside it (name, rating, distance). A plain keyword search is ignored by Zomato unless it carries what the app attaches when an
autosuggest entry is tapped, so this shows the generic nearby list. Read-only: nothing is saved, and no session or token is printed."""
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.competition import zomato
from apps.competition.models import MarketSpot


def restaurants_in(node, out=None, depth=0):
    """Every restaurant card found anywhere inside a block (a carousel keeps its cards a level or two down)."""
    out = [] if out is None else out
    if depth > 7:
        return out
    if isinstance(node, dict):
        for k, v in node.items():
            if k.startswith("v2_res_snippet") and isinstance(v, dict):
                out.append(zomato._restaurant(v))
            else:
                restaurants_in(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            restaurants_in(v, out, depth + 1)
    return out


def outline(raw: dict) -> list[dict]:
    rows = []
    for item in raw.get("results") or []:
        kind = (item.get("layout_config") or {}).get("snippet_type") or next(iter(k for k in item if k != "layout_config"), "?")
        title = zomato._text((item.get(kind) or {}).get("title")) if isinstance(item.get(kind), dict) else ""
        rows.append({"kind": kind, "title": title, "restaurants": restaurants_in(item)})
    return rows


class Command(BaseCommand):
    help = "Show the blocks and restaurants Zomato's search returns for a name (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("outlet", help="the outlet's number, or part of its name")
        parser.add_argument("query", nargs="?", default="", help="what to search for (default: the outlet's brand name)")

    def handle(self, *args, outlet, query, **opts):
        spots = MarketSpot.objects.filter(platform="zomato").select_related("outlet__brand")
        spots = spots.filter(outlet_id=int(outlet)) if outlet.isdigit() else spots.filter(
            Q(outlet__outlet_name__icontains=outlet) | Q(outlet__brand__name__icontains=outlet) | Q(outlet__area__icontains=outlet))
        found = list(spots[:10])
        if len(found) != 1:
            raise CommandError("Pass the outlet's number: " + "; ".join(f"{x.outlet_id} {x.outlet.outlet_name}" for x in found) if found else "No outlet with a Zomato location matches.")
        a = found[0]
        spot = {**a.details, "lat": a.lat, "lng": a.lng, "city_id": a.city_id}
        query = query or a.outlet.brand.name
        self.stdout.write(f"Searching {query!r} at {a.outlet.outlet_name} ({a.lat}, {a.lng})")
        raw = []
        zomato.search_restaurants(spot, query, raw_out=raw)
        blocks = outline(raw[0]) if raw else []
        names = set()
        for i, b in enumerate(blocks, 1):
            self.stdout.write(f"\n[{i}] {b['kind']}  {b['title']!r}  ({len(b['restaurants'])} restaurants)")
            for r in b["restaurants"][:8]:
                names.add(r.get("name"))
                self.stdout.write(f"     - {r.get('name')}  rating {r.get('rating')}  {r.get('distance_km')} km")
        self.stdout.write(f"\nTop-level keys of the answer: {sorted(raw[0].keys()) if raw else []}")
