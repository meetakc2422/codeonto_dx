"""'All outlets of this brand' on a Zomato competitor: reading the app's list, and who may see it (SocialSpork staff only)."""

from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from . import markets, zomato
from .models import MarketRestaurant, MarketSpot


def card(res_id, area, when_far, brand_rating, for_you):
    """One outlet card as the app sends it: the id in the link, then the texts in the order the screen shows them."""
    texts = [area, when_far, brand_rating, "For you", for_you] if for_you else [area, when_far]
    return {"layout_config": {"snippet_type": "v4_image_text_snippet_type_2", "id": f"chain_page_{res_id}"},
            "v4_image_text_snippet_type_2": {"items": [{"click_action": {"type": "deeplink", "deeplink": {"url": f"zomato://order/{res_id}?x=1"}},
                                                        "title": {"text": texts[0]}, "subtitle": {"text": texts[1]},
                                                        "rating_snippets": [{"toggle_rating": {"on_state_data": {"title": {"text": t}}}} for t in texts[2:]]}]}}


SAMPLE = {"results": [
    card("2195", "Connaught Place, New Delhi", "35–40 mins • 1.7 km", "4.6", "4.3"),
    card("100", "Paharganj, New Delhi", "50–55 mins • 2.7 km", "4.6", "4.2"),
    {"layout_config": {"snippet_type": "action_snippet_type_2"},
     "action_snippet_type_2": {"button": {"click_action": {"action_list": [
         {"type": "add_snippets", "add_snippets": {"items": [
             card("300", "Sector 18, Noida", "Outside delivery range", "", ""),
             card("100", "Paharganj, New Delhi", "50–55 mins • 2.7 km", "4.6", "4.2"),  # repeated: listed once
             card("400", "Manesar, Gurgaon", "Currently not accepting orders", "4.6", "4.1")]}},
         {"type": "remove_snippets", "remove_snippets": {"snippet_ids": ["x"]}}]}}}}]}


class ParseTests(SimpleTestCase):
    def setUp(self):
        self.rows = zomato.parse_chain_outlets(SAMPLE)
        self.by = {r["res_id"]: r for r in self.rows}

    def test_outlets_inside_the_see_all_button_are_read_and_listed_once(self):
        self.assertEqual([r["res_id"] for r in self.rows], ["2195", "100", "300", "400"])

    def test_area_city_time_distance_and_the_outlets_own_rating(self):
        r = self.by["2195"]
        self.assertEqual((r["area"], r["city"], r["delivery_time"], r["distance_km"], r["status"]), ("Connaught Place", "New Delhi", "35–40 mins", 1.7, ""))
        self.assertEqual(r["rating"], 4.3)  # the number after "For you", not the brand-wide 4.6

    def test_an_outlet_that_does_not_deliver_here_says_why(self):
        self.assertEqual(self.by["300"]["status"], "Outside delivery range")
        self.assertEqual(self.by["400"]["status"], "Currently not accepting orders")
        self.assertIsNone(self.by["300"]["distance_km"])

    def test_nothing_to_read_gives_an_empty_list(self):
        self.assertEqual(zomato.parse_chain_outlets({}), [])

    def test_the_brand_id_is_found_in_a_restaurant_page(self):
        self.assertEqual(zomato._chain_id({"a": {"post_body": '{"action":"add","chain_id":"931","res_id":"2195"}'}}), "931")
        self.assertIsNone(zomato._chain_id({"a": 1}))

    def test_the_filter_names_the_brand_and_delivery(self):
        import base64, json
        parts = json.loads(base64.b64decode(zomato._chain_filter("931")))
        self.assertEqual([json.loads(p) for p in parts], [{"chain_id": 931}, {"context": "delivery"}])


class EndpointTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Us", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Main", city="Delhi")
        MarketSpot.objects.create(outlet=cls.outlet, platform="zomato", title="Main", lat=28.6, lng=77.2, city_id="1")
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)
        cls.client_user = get_user_model().objects.create_user("cust", password="x")

    def setUp(self):
        cache.clear()
        self.url = f"/api/brands/{self.brand.id}/competition/{self.outlet.id}/zomato/restaurants/2195/outlets"

    def get(self, user, **params):
        c = APIClient()
        c.force_authenticate(user)
        return c.get(self.url, params)

    def test_a_client_is_refused(self):
        with mock.patch.object(markets.MARKETS["zomato"], "chain_outlets") as called:
            self.assertEqual(self.get(self.client_user).status_code, 403)
        called.assert_not_called()

    def test_staff_get_the_outlets_and_the_second_look_is_kept(self):
        got = {"chain_id": "931", "name": "KFC", "outlets": [{"res_id": "2195", "area": "Connaught Place"}]}
        with mock.patch.object(markets.MARKETS["zomato"], "chain_outlets", return_value=dict(got)) as called:
            first = self.get(self.staff)
            second = self.get(self.staff)
            refreshed = self.get(self.staff, refresh=1)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json()["outlets"][0]["res_id"], "2195")
        self.assertEqual(second.json()["name"], "KFC")
        self.assertEqual(refreshed.status_code, 200)
        self.assertEqual(called.call_count, 2)  # once, then again only on refresh

    def test_a_zomato_failure_is_a_plain_message(self):
        with mock.patch.object(markets.MARKETS["zomato"], "chain_outlets", side_effect=zomato.ZomatoAppError("blocked")):
            r = self.get(self.staff)
        self.assertEqual(r.status_code, 502)
        self.assertIn("didn't answer", r.json()["detail"])

    def test_swiggy_says_it_is_not_available_yet(self):
        c = APIClient()
        c.force_authenticate(self.staff)
        r = c.get(self.url.replace("/zomato/", "/swiggy/"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["outlets"], [])


class OrdersNumberTests(SimpleTestCase):
    def test_rounded_figures_become_numbers(self):
        for text, num in [("14K+", 14000), ("1.2K", 1200), ("53K+", 53000), ("2L+", 200000), ("950", 950), ("", None), ("many", None)]:
            self.assertEqual(zomato.orders_number(text), num, text)


class FiguresAndDownloadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Us", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Main", city="Delhi")
        MarketSpot.objects.create(outlet=cls.outlet, platform="zomato", title="Main", lat=28.6, lng=77.2, city_id="1")
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)
        cls.client_user = get_user_model().objects.create_user("cust", password="x")

    def setUp(self):
        cache.clear()
        self.base = f"/api/brands/{self.brand.id}/competition/{self.outlet.id}/zomato/restaurants/2195"
        from django.utils import timezone

        items = [{"name": "Fries", "category": "Sides", "price": 99, "veg": True, "reorder_score": 0.94, "tags": [], "in_stock": True},
                 {"name": "Zinger", "category": "Burgers", "price": 255, "veg": False, "reorder_score": 0.86, "tags": [], "in_stock": True},
                 {"name": "Cola", "category": "Drinks", "price": 60, "veg": True, "reorder_score": None, "tags": [], "in_stock": True}]
        MarketRestaurant.objects.create(platform="zomato", res_id="2195", name="KFC", rating=4.7, items=items, info={"orders_12m": "14K+"}, menu_refreshed_at=timezone.now())
        self.listing = {"chain_id": "931", "name": "KFC", "outlets": [
            {"res_id": "2195", "area": "Connaught Place", "city": "New Delhi", "rating": 4.3, "status": "", "delivery_time": "", "distance_km": None},
            {"res_id": "9", "area": "Sector 18", "city": "Noida", "rating": 4.1, "status": "Outside delivery range", "delivery_time": "", "distance_km": None}]}

    def get(self, user, path, **params):
        c = APIClient()
        c.force_authenticate(user)
        return c.get(self.base + path, params)

    def test_the_list_carries_what_is_already_saved_and_leaves_the_rest_blank(self):
        with mock.patch.object(markets.MARKETS["zomato"], "chain_outlets", return_value=self.listing):
            rows = self.get(self.staff, "/outlets").json()["outlets"]
        read, unread = rows
        self.assertEqual((read["orders_12m"], read["orders_num"], read["overall_rating"], read["highly_count"]), ("14K+", 14000, 4.7, 2))
        self.assertEqual(read["top_items"], ["Fries", "Zinger"])
        self.assertNotIn("read_at", unread)

    def test_figures_read_one_outlet_and_clients_are_refused(self):
        r = MarketRestaurant.objects.get(res_id="2195")
        with mock.patch("apps.competition.market_api.load_menu", return_value=r) as load:
            self.assertEqual(self.get(self.client_user, "/figures").status_code, 403)
            load.assert_not_called()
            got = self.get(self.staff, "/figures")
        self.assertEqual(got.status_code, 200)
        self.assertEqual((got.json()["orders_num"], got.json()["top_items"]), (14000, ["Fries", "Zinger"]))

    def test_a_failed_read_is_a_plain_message(self):
        with mock.patch("apps.competition.market_api.load_menu", side_effect=zomato.ZomatoAppError("blocked")):
            self.assertEqual(self.get(self.staff, "/figures").status_code, 502)

    def test_the_excel_has_the_outlets_the_items_and_is_staff_only(self):
        from io import BytesIO

        from openpyxl import load_workbook

        with mock.patch.object(markets.MARKETS["zomato"], "chain_outlets", return_value=self.listing):
            self.assertEqual(self.get(self.client_user, "/outlets.xlsx").status_code, 403)
            r = self.get(self.staff, "/outlets.xlsx")
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Outlets", "Highly ordered items", "Notes"])
        rows = list(wb["Outlets"].iter_rows(values_only=True))
        self.assertEqual(rows[1][:6], ("2195", "Connaught Place", "New Delhi", 4.7, "14K+", 14000))
        self.assertEqual(rows[1][8], "Fries; Zinger")
        self.assertEqual(rows[2][4:6], (None, None))  # never read: blank, not zero
        self.assertEqual([x[2] for x in list(wb["Highly ordered items"].iter_rows(values_only=True))[1:]], ["Fries", "Zinger"])
