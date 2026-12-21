from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.competition.models import MarketRestaurant
from apps.consult import menu, menu_api, menu_facts
from apps.consult.tests import Base
from apps.outlets.models import BrandOutlet


def dish(n, category="Mains", photo=True, desc="Good", stock=True, price=200, tags=()):
    return {"name": f"Dish {n}", "category": category, "has_photo": photo, "desc": desc, "in_stock": stock, "price": price, "tags": list(tags)}


class ScoreTests(SimpleTestCase):
    def full(self):
        return [dish(i, price=p, tags=["Bestseller"] if i == 0 else []) for i, p in enumerate([100, 200, 200, 300, 200])]

    def test_a_complete_menu_has_nothing_to_fix(self):
        got = menu.score(self.full(), [{"name": "Meal"}])
        self.assertEqual((got["score"], got["fixes"]), (89, []))

    def test_the_score_is_the_start_plus_the_fitted_points(self):
        items = [{**dish(i), "addon": i < 5, "desc": "x" if i < 5 else ""} for i in range(10)]
        self.assertEqual(menu.score(items)["score"], round(18 + 32 + 15 * .5 / .9 + 24 * (2 / 3 + .5 / 3)))

    def test_the_biggest_gaps_come_first_and_name_the_dishes(self):
        items = [dish(i, photo=i < 2, desc="" if i < 1 else "x", price=200) for i in range(10)]
        got = menu.score(items, [])
        self.assertEqual(got["fixes"][0]["key"], "photos")
        self.assertEqual(got["fixes"][0]["title"], "Add photos to 8 dishes")
        self.assertEqual(len(got["fixes"][0]["dishes"]), 8)
        self.assertEqual(len(got["fixes"]), 3)
        self.assertLess(got["score"], 70)

    def test_photos_on_nine_dishes_in_ten_and_a_few_add_ons_count_as_zomato_counts_them(self):
        items = [{**dish(i, photo=i < 90), "addon": i < 14} for i in range(100)]
        got = {p["key"]: p["got"] for p in menu.score(items)["parts"]}
        self.assertEqual((got["photos"], got["addon"]), (32, round(24 * (2 / 3 + .14 / 3))))

    def test_swiggy_is_not_asked_to_mark_bestsellers(self):
        items = [dish(i, price=p) for i, p in enumerate([100, 200, 200, 300])]
        self.assertEqual(menu.score(items, [{"name": "Meal"}], "swiggy")["fixes"], [])
        self.assertEqual([f["key"] for f in menu.score(items, [{"name": "Meal"}], "zomato")["fixes"]], ["marked"])

    def test_an_empty_menu_has_no_score(self):
        self.assertIsNone(menu.score([]))

    def test_the_ad_rule(self):
        tone = lambda s, cart, usual: menu.ad_advice(s, cart, usual, 3)["tone"]
        self.assertEqual(tone(50, 0.2, 0.4), "bad")
        self.assertEqual(tone(50, None, None), "bad")
        self.assertEqual(tone(50, 0.4, 0.4), "warn")
        self.assertEqual(menu.ad_advice(90, 0.2, 0.4, 0)["title"], "Check before adding ads")
        self.assertEqual(tone(90, None, None), "warn")
        self.assertEqual(tone(90, 0.4, 0.4), "good")


class FactsTests(SimpleTestCase):
    def items(self, n=12, addon=True, name="Dish"):
        return [{**dish(i), "name": f"{name} {i}", "addon": addon, "section": "S"} for i in range(n)]

    def test_the_figures_are_counted(self):
        got = menu_facts.facts(self.items(addon=False))
        self.assertEqual((got["dishes"], got["addon"], got["photo"], got["price"]), (12, 0, 1, 200))

    def test_a_short_menu_or_one_without_add_on_data_is_not_compared(self):
        self.assertIsNone(menu_facts.facts(self.items(n=3)))
        self.assertIsNone(menu_facts.facts([dish(i) for i in range(20)]))

    def test_what_two_competitors_sell_and_we_do_not(self):
        rivals = [self.items(name="Chicken Biryani"), self.items(name="Veg Biryani"), self.items(name="Cheese Pizza")]
        self.assertEqual(menu_facts.missing(self.items(name="Burger"), rivals), [{"kind": "Biryani", "at": 2}])

    def test_missing_add_ons_become_a_fix(self):
        got = menu.score(self.items(addon=False), [{"name": "Meal"}])
        self.assertEqual(got["fixes"][0]["key"], "addon")


class MenuReportTests(Base):
    def test_cart_is_compared_with_the_other_outlets_and_the_report_uses_the_saved_menu(self):
        peers = [self.o1, self.o2] + [BrandOutlet.objects.create(brand=self.brand, outlet_name=f"P{i}", area=f"A{i}") for i in range(2)]
        day = timezone.localdate() - timedelta(days=1)
        for k, o in enumerate(peers):
            self.put(o, "menu_views", day, 1000)
            self.put(o, "add_to_cart", day, 100 if k == 0 else 400)
            self.put(o, "ad_spend", day, 4000)
        r = MarketRestaurant.objects.create(platform="zomato", res_id="9", name="Mine", menu_refreshed_at=timezone.now(),
                                            items=[dish(i, photo=False, desc="") for i in range(5)])
        got = menu_api.report(peers[0], "zomato", r)["menu"]
        self.assertEqual((got["cart"]["rate"], got["cart"]["usual"], got["cart"]["against"], got["cart"]["ad_week"]), (0.1, 0.4, "your other outlets", 1000))
        self.assertEqual(got["ads"]["tone"], "bad")
        self.assertIsNone(menu_api.report(peers[0], "zomato", None)["menu"])

    def test_the_endpoint_is_staff_only_and_lists_the_clients_outlets(self):
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("o", password="x"))
        self.assertEqual(api.get("/api/staff/consultations/menu").status_code, 403)
        api.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))
        rows = api.get("/api/staff/consultations/menu", {"client": self.brand.client_id}).data["outlets"]
        self.assertEqual(len(rows), BrandOutlet.objects.filter(brand__client_id=self.brand.client_id).count())
        got = api.get("/api/staff/consultations/menu", {"outlet": self.o1.id, "platform": "zomato"}).data
        self.assertIsNone(got["menu"])
