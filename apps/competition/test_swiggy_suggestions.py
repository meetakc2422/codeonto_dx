from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from .market_api import pick_swiggy_suggestions
from .models import MarketSpot


def row(rid, name, rating=4.2, km=None, cuisines=None, cost="", area="X"):
    return {"res_id": rid, "name": name, "rating": rating, "offers": [], "is_ad": False, "distance_km": km, "delivery_time": "30-35 mins",
            "area": area, "image": "", "cuisines": cuisines or [], "cost_for_two": cost, "votes": ""}


# what Swiggy listed for 'Tandoor Affaire' at Golf Course (names, ratings and order as seen on the server; cuisines and prices are made up for the tests)
LISTED = [row("1", "Tandoor Affaire", 3.6, cuisines=["North Indian", "Mughlai"], cost="₹800 for two"),
          row("2", "Tandoor Affaire - Since 1999", 3.9, cuisines=["North Indian", "Mughlai"], cost="₹1300 for two"),
          row("3", "Tandoor", 3.8, cuisines=["North Indian", "Biryani"], cost="₹900 for two"),
          row("4", "Chicken Inn- Pandara Road Since 1960", 4.3, cuisines=["North Indian", "Mughlai"], cost="₹1200 for two"),
          row("5", "Pind Balluchi", 4.1, cuisines=["North Indian", "Biryani"], cost="₹1400 for two"),
          row("6", "Cafe Amudham", 4.4, cuisines=["South Indian"], cost="₹300 for two"),
          row("7", "Haldiram's", 4.3, cuisines=["North Indian", "Sweets"], cost="₹400 for two"),
          row("8", "Baba's", 4.3, cuisines=["North Indian", "Mughlai"], cost="₹1100 for two"),
          row("9", "Gulati", 4.3, cuisines=["North Indian"], cost="₹1500 for two"),
          row("10", "Bad Rated Dhaba", 2.4, cuisines=["North Indian"], cost="₹1000 for two")]


class PickSwiggySuggestions(SimpleTestCase):
    def names(self, **kw):
        picks, _ = pick_swiggy_suggestions(kw.pop("rows", LISTED), kw.pop("brand", "tandoor affaire"), kw.pop("tracked", set()), **kw)
        return [p["name"] for p in picks]

    def test_own_branches_poor_ratings_and_unrelated_cuisines_are_left_out(self):
        got = self.names()
        self.assertNotIn("Tandoor Affaire", got)
        self.assertNotIn("Tandoor Affaire - Since 1999", got)
        self.assertNotIn("Bad Rated Dhaba", got)
        self.assertNotIn("Cafe Amudham", got)  # South Indian only: shares no cuisine with ours

    def test_a_similarly_priced_place_comes_before_a_much_cheaper_one(self):
        # ours is about ₹800 for two; Haldiram's (₹400) is far cheaper, so it falls behind even though Swiggy listed it earlier than Baba's
        got = self.names(limit=10)
        self.assertLess(got.index("Baba's"), got.index("Haldiram's"))
        self.assertLess(got.index("Chicken Inn- Pandara Road Since 1960"), got.index("Haldiram's"))

    def test_otherwise_swiggys_order_is_kept(self):
        got = self.names()
        self.assertEqual(got[:2], ["Tandoor", "Chicken Inn- Pandara Road Since 1960"])

    def test_at_most_four_and_tracked_ones_are_skipped(self):
        self.assertEqual(len(self.names()), 4)
        self.assertNotIn("Tandoor", self.names(tracked={"3"}))

    def test_far_places_are_dropped_when_the_distance_is_known(self):
        rows = [*LISTED[:1], row("20", "Far Away Grill", 4.5, km=9.0, cuisines=["North Indian"]), row("21", "Near Grill", 4.0, km=1.2, cuisines=["North Indian"])]
        self.assertEqual(self.names(rows=rows), ["Near Grill"])

    def test_it_reports_what_ours_looks_like(self):
        _, info = pick_swiggy_suggestions(LISTED, "tandoor affaire", set())
        self.assertEqual(info["our_cuisines"], ["Biryani"][:0] + ["Mughlai", "North Indian"])
        self.assertEqual(info["our_cost_text"], "₹800 for two")

    def test_nothing_listed_gives_no_picks(self):
        self.assertEqual(self.names(rows=[]), [])


class SwiggySuggestedEndpoint(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Tandoor Affaire", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Golf Course", city="Gurugram")
        MarketSpot.objects.create(outlet=cls.outlet, platform="swiggy", title="Golf Course", lat=28.44, lng=77.10, city_id="3", details={"city": "Gurgaon"})
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def setUp(self):
        cache.clear()

    def get(self):
        c = APIClient()
        c.force_authenticate(self.user)
        return c.get(f"/api/brands/{self.brand.id}/competition/{self.outlet.id}/swiggy/suggested")

    def test_the_swiggy_tab_now_suggests_competitors(self):
        with mock.patch("apps.competition.markets.Swiggy.similar", return_value=LISTED):
            r = self.get()
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["source"], "similar")
        self.assertEqual(len(data["suggestions"]), 4)
        self.assertEqual(data["advertisers"], [])
        self.assertNotIn("Tandoor Affaire", [s["name"] for s in data["suggestions"]])
        self.assertTrue(all(s["cost_text"] for s in data["suggestions"]))

    def test_swiggy_being_down_is_a_plain_message_not_a_crash(self):
        from . import swiggy
        with mock.patch("apps.competition.markets.Swiggy.similar", side_effect=swiggy.SwiggyAppError("down")):
            r = self.get()
        self.assertIn(r.status_code, (502, 503))
        self.assertIn("detail", r.json())

    def test_the_search_is_kept_for_half_an_hour(self):
        with mock.patch("apps.competition.markets.Swiggy.similar", return_value=LISTED) as m:
            self.get()
            self.get()
        self.assertEqual(m.call_count, 1)
