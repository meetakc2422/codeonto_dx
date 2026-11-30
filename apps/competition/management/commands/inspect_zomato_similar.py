"""Open a restaurant the way the app does when you tap it in the search box, and print what comes back: the restaurant, then Zomato's own "similar options".

    python manage.py inspect_zomato_similar <outlet number or part of its name> ["restaurant name to type"] [--pick N] [--spot-from LAT,LNG]

Steps, as the app does them: type the name (autosuggest), take the Nth restaurant suggestion, read its restaurant id, chain id and search id, then ask
for the first results page with that chain boosted and no keyword. Prints each block of the answer: its kind, any text it shows (headers such as
"Similar options"), and the restaurants inside it with rating and distance. Read-only: nothing is saved, and no session or token is printed."""
import base64
import json

from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from apps.competition import zomato
from apps.competition.management.commands.inspect_zomato_search import plain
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


def texts_in(node, out=None, depth=0):
    """The readable texts of a block (headers and labels), in order."""
    out = [] if out is None else out
    if depth > 8:
        return out
    if isinstance(node, dict):
        t = node.get("text")
        if isinstance(t, str) and t.strip() and not t.startswith(("http", "zomato://")):
            out.append(t.strip())
        for v in node.values():
            texts_in(v, out, depth + 1)
    elif isinstance(node, list):
        for v in node:
            texts_in(v, out, depth + 1)
    return out


def outline(raw: dict) -> list[dict]:
    rows = []
    for item in raw.get("results") or []:
        kind = (item.get("layout_config") or {}).get("snippet_type") or next(iter(k for k in item if k != "layout_config"), "?")
        rows.append({"kind": kind, "texts": list(dict.fromkeys(texts_in(item)))[:6], "restaurants": restaurants_in(item)})
    return rows


def chain_of(card: dict) -> str | None:
    """The chain id the app files a tapped restaurant under: it sits in the card's 'recent search' hook."""
    for a in card.get("secondary_click_actions") or []:
        try:
            pb = json.loads(((a.get("api_call_on_tap") or {}).get("postback_params")) or "{}")
        except ValueError:
            continue
        if pb.get("entity_type") == "chain" and pb.get("entity_id"):
            return str(pb["entity_id"])
    return None


def b64(obj) -> str:
    return base64.b64encode(json.dumps(obj, separators=(",", ":")).encode()).decode()


class Command(BaseCommand):
    help = "Open a restaurant from the search box as the app does and show Zomato's similar options (read-only)."

    def add_arguments(self, parser):
        parser.add_argument("outlet", help="the outlet's number, or part of its name")
        parser.add_argument("query", nargs="?", default="", help="what to type (default: the outlet's brand name)")
        parser.add_argument("--pick", type=int, default=1, help="which restaurant suggestion to open (default 1, the first)")

    def handle(self, *args, outlet, query, pick, **opts):
        spots = MarketSpot.objects.filter(platform="zomato").select_related("outlet__brand")
        spots = spots.filter(outlet_id=int(outlet)) if outlet.isdigit() else spots.filter(
            Q(outlet__outlet_name__icontains=outlet) | Q(outlet__brand__name__icontains=outlet) | Q(outlet__area__icontains=outlet))
        found = list(spots[:10])
        if len(found) != 1:
            raise CommandError("Pass the outlet's number: " + "; ".join(f"{x.outlet_id} {x.outlet.outlet_name}" for x in found) if found else "No outlet with a Zomato location matches.")
        a = found[0]
        place = {**a.details, "lat": a.lat, "lng": a.lng, "city_id": a.city_id}
        query = query or a.outlet.brand.name
        self.stdout.write(f"Typing {query!r} at {a.outlet.outlet_name} ({a.lat}, {a.lng})")

        # 1. autosuggest, as typing in the search box
        import uuid
        search_id = uuid.uuid4().hex.upper()
        body = {"search_key": query, "keyword": query, "page_type": "delivery_home", "is_map": False, "location": zomato._search_location(place),
                "boost_ac_entity": False, "postback_params": "{}", "post_filters": [json.dumps({"category_context": "delivery_home"})], "search_id": search_id}
        sug = zomato.post("gateway/search/v1/get_suggestions", body, place["lat"], place["lng"], place["city_id"])
        cards = []
        for item in sug.get("results") or []:
            card = item.get(item.get("type", "")) or {}
            meta = next((t for t in zomato._tracking(card) if "entity_type" in t), {})
            if meta.get("entity_type") == "restaurant" and chain_of(card):
                cards.append((card, meta))
        for i, (card, meta) in enumerate(cards, 1):
            self.stdout.write(f"  restaurant suggestion {i}: {zomato._text(card.get('name'))}  (restaurant {meta.get('entity_id')}, chain {chain_of(card)})")
        if not cards:
            raise CommandError("Autosuggest had no restaurant suggestion for that name.")
        card, meta = cards[min(max(pick, 1), len(cards)) - 1]
        name, rid, chain = zomato._text(card.get("name")), meta.get("entity_id"), chain_of(card)

        # 2. the first results page, as the app asks for it after the tap
        tracking = json.dumps({"prev_entity": f"restaurant:{rid}", "prev_page": "autosuggest", "root_section": "autosuggest", "source": "autosuggest"}, separators=(",", ":"))
        req = {"request_type": "initial", "is_refresh_page_action": False, "deeplink_filters": b64([json.dumps({"context": "delivery"}, separators=(",", ":"))]), "count": 10,
               "boosting_chain_params": b64({"boost_chain_ids": [int(chain)], "interstitial_res_name": name.replace(" ", "+"), "serviceability_reason_code": 2}),
               "previous_search_id": meta.get("search_id") or search_id, "tracking_params": tracking, "additional_filters": {}, "removed_snippet_ids": [],
               "page_index": "1", "location": zomato._search_location(place), "is_gold_mode_on": False, "keyword": "", "load_more": False}
        raw = zomato.post("gateway/search/v1/get_search_results", req, place["lat"], place["lng"], place["city_id"])
        self.stdout.write(f"\nOpened {name!r}: restaurant {rid}, chain {chain}. Top-level keys: {sorted(raw.keys())}")
        for i, b in enumerate(outline(raw), 1):
            self.stdout.write(f"\n[{i}] {b['kind']}  texts={b['texts']}  ({len(b['restaurants'])} restaurants)")
            for r in b["restaurants"][:10]:
                self.stdout.write(f"     - {r.get('name')}  rating {r.get('rating')}  {r.get('distance_km')} km  {r.get('cuisines') or ''}")
