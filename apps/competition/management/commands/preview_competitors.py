"""Show the competitors the page would suggest for an outlet if it looked from a different address, without changing where the outlet stands.

    python manage.py preview_competitors <outlet number, or words from its name or area> "<address to look from>" [--pick N]

Example:  python manage.py preview_competitors "tandoor chanakyapuri" "Chanakyapuri, New Delhi"

It does what the page's "Look from another area" does: the address is looked up with Zomato's own location search, and the same
suggestion search the competition page runs is repeated from there. Prints where the address resolved to, then the picks. The outlet's saved
location is not touched. No session or token is printed."""
import json

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.competition import market_api
from apps.competition.markets import MARKETS
from apps.competition.models import MarketSpot
from apps.outlets.models import BrandOutlet

DELHI = {"lat": 28.6139, "lng": 77.2090}


class Command(BaseCommand):
    help = "Preview the suggested competitors for an outlet from another address (read-only for the outlet's saved location)."

    def add_arguments(self, parser):
        parser.add_argument("outlet", help="the outlet's number, or words from its brand, name or area")
        parser.add_argument("address", help="where to look from, as you would type it in the app")
        parser.add_argument("--pick", type=int, default=1, help="which of the address matches to use (default 1, the first)")

    def handle(self, *args, outlet, address, pick, **opts):
        if outlet.isdigit():
            found = list(BrandOutlet.objects.filter(pk=int(outlet)).select_related("brand"))
        else:
            words = outlet.lower().split()
            found = [o for o in BrandOutlet.objects.filter(is_active=True).select_related("brand")
                     if all(w in f"{o.brand.name} {o.outlet_name} {o.area} {o.city}".lower() for w in words)]
        if len(found) != 1:
            raise CommandError("Pass the outlet's number: " + "; ".join(f"{o.id} {o.brand.name} · {o.outlet_name} · {o.area}" for o in found[:12]) if found else "No outlet matches.")
        o = found[0]
        m = MARKETS["zomato"]
        saved = MarketSpot.objects.filter(outlet=o, platform="zomato").first()
        near = {"lat": saved.lat, "lng": saved.lng} if saved else DELHI
        self.stdout.write(f"Outlet {o.id}: {o.brand.name} · {o.outlet_name} · {o.area}")
        self.stdout.write(f"Saved location: {saved.title if saved else 'none'} ({near['lat']}, {near['lng']})")
        matches = m.locations(address, near["lat"], near["lng"])
        if not matches:
            raise CommandError("Zomato's location search found nothing for that address.")
        for i, x in enumerate(matches[:5], 1):
            self.stdout.write(f"  match {i}: {x['title']}  {x['address']}  {x['distance']}")
        chosen = matches[min(max(pick, 1), len(matches)) - 1]
        d = m.confirm(chosen["pick"])
        spot = {k: d.get(k) for k in m.SPOT_KEYS}
        self.stdout.write(f"\nLooking from match {pick}: {d.get('title')} ({spot.get('lat')}, {spot.get('lng')})")
        user = get_user_model().objects.filter(is_staff=True).order_by("id").first()
        request = APIRequestFactory().get("/", {"spot": json.dumps(spot)})
        force_authenticate(request, user=user)
        resp = market_api.suggested(request, o.brand_id, o.id, "zomato")
        data = resp.data
        if not data.get("suggestions"):
            self.stdout.write(f"\nNo suggestions: {data.get('detail', 'none returned')}")
            return
        self.stdout.write(f"\nCuisines used: {', '.join(data.get('cuisines') or [])}\nSuggested competitors:")
        for r in data["suggestions"]:
            self.stdout.write(f"  - {r['name']}  rating {r.get('rating')}  {r.get('distance_km')} km  matches: {', '.join(r.get('cuisines') or [])}  {r.get('offer') or ''}")
