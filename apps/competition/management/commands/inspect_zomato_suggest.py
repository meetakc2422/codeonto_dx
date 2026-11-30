"""Show what Zomato's autosuggest holds for a restaurant name: the ids, entity types and tracking data of each suggestion.

    python manage.py inspect_zomato_suggest <outlet number or part of its name> "<restaurant name>"

The app's "similar options" search is opened by tapping a restaurant suggestion, and it needs three things from the suggestion round: the
restaurant's id, the chain id to put first, and the search id. This prints where each of those sits, so the same search can be built.
Read-only: nothing is saved, and no session or token is printed."""
import json
import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.competition import zomato
from apps.competition.management.commands.inspect_zomato_search import plain
from apps.competition.models import MarketSpot


class Command(BaseCommand):
    help = "Print the ids and tracking data inside Zomato's autosuggest answer for a name (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("outlet", help="the outlet's number, or part of its name")
        parser.add_argument("name", help="what to type in the search box, e.g. the restaurant's name")
        parser.add_argument("--all", action="store_true", help="show every suggestion, not only the first five")

    def handle(self, *args, outlet, name, all, **opts):
        spots = MarketSpot.objects.filter(platform="zomato").select_related("outlet__brand")
        spots = spots.filter(outlet_id=int(outlet)) if outlet.isdigit() else spots.filter(
            Q(outlet__outlet_name__icontains=outlet) | Q(outlet__brand__name__icontains=outlet) | Q(outlet__area__icontains=outlet))
        found = list(spots[:10])
        if len(found) != 1:
            raise CommandError("Pass the outlet's number: " + "; ".join(f"{x.outlet_id} {x.outlet.outlet_name}" for x in found) if found else "No outlet with a Zomato location matches.")
        a = found[0]
        place = {**a.details, "lat": a.lat, "lng": a.lng, "city_id": a.city_id}
        search_id = uuid.uuid4().hex.upper()
        body = {"search_key": name, "keyword": name, "page_type": "delivery_home", "is_map": False, "location": zomato._search_location(place),
                "boost_ac_entity": False, "postback_params": "{}", "post_filters": [json.dumps({"category_context": "delivery_home"})], "search_id": search_id}
        r = zomato.post("gateway/search/v1/get_suggestions", body, place["lat"], place["lng"], place["city_id"])
        self.stdout.write(f"Typed {name!r} at {a.outlet.outlet_name} ({a.lat}, {a.lng}). We sent search_id {search_id}.")
        self.stdout.write(f"Top-level keys of the answer: {sorted(r.keys())}")
        for k, v in r.items():  # the answer's own plain fields (a search id of its own, if there is one)
            if k != "results" and isinstance(v, (str, int, float, bool)) and len(str(v)) < 120:
                self.stdout.write(f"  {k} = {v!r}")
        results = r.get("results") or []
        self.stdout.write(f"{len(results)} suggestions")
        for i, item in enumerate(results if all else results[:5], 1):
            kind = item.get("type", "") or (item.get("layout_config") or {}).get("snippet_type", "")
            card = item.get(item.get("type", "")) or {}
            self.stdout.write(f"\n== suggestion {i}: {zomato._text(card.get('name'))!r}  ({kind})")
            for k, v in plain({k: v for k, v in item.items() if k not in (kind, "tracking_data")}).items():
                self.stdout.write(f"  [item] {k} = {v!r}")
            for k, v in plain({k: v for k, v in card.items() if k != "tracking_data"}).items():
                self.stdout.write(f"  [card] {k} = {v!r}")
            for t in zomato._tracking(card):
                self.stdout.write("  tracking: " + json.dumps(plain(t), ensure_ascii=False)[:1200])
            # a strip of recommended chains: every item, with its Ad tag (the plain fields above show only the first)
            strip = item.get("image_text_snippet_type_30") or {}
            for n, it in enumerate(strip.get("items") or [], 1):
                tag = ((it.get("tag") or {}).get("title") or {}).get("text") or ""
                self.stdout.write(f"  strip item {n}: {zomato._text(it.get('title'))!r}  tag={tag!r}  " + json.dumps(plain({k: v for k, v in (it.get("click_action") or {}).items()}), ensure_ascii=False)[:500])
