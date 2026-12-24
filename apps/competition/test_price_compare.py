"""Zomato against Swiggy prices of the same outlet (price_compare.py)."""

import io

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.utils.timezone import now
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from .models import MenuWatch, OutletMenu
from .price_compare import compare


def menu(*dishes):
    return {str(i): {"name": n, "price": p} for i, (n, p) in enumerate(dishes)}


class Compare(SimpleTestCase):
    def test_same_name_different_price_is_found_and_equal_prices_are_not(self):
        r = compare(menu(("Chilli Paneer (8pcs)", 300), ("Ramen & Rice", 500), ("Coke", 60)), menu(("chilli  paneer - 8 Pcs", 330), ("Ramen and Rice", 500.0), ("Coke", 50)))
        self.assertEqual(r["both"], 3)
        self.assertEqual([(d["dish"], d["zomato"], d["swiggy"], d["diff"], d["pct"]) for d in r["differ"]], [("Chilli Paneer (8pcs)", 300, 330, 30, 10.0), ("Coke", 60, 50, -10, -16.7)])

    def test_sizes_and_different_dishes_are_never_paired(self):
        r = compare(menu(("Dal Half", 200), ("Veg Roll", 100), ("Momos 6 pcs", 120), ("Fries", 90)), menu(("Dal Full", 350), ("Egg Roll", 130), ("Momos 8 pcs", 160), ("Peri Peri Fries", 120)), full=True)
        self.assertEqual((r["both"], r["differ"], r["close"]), (0, [], []))
        self.assertEqual((len(r["only_zomato"]), len(r["only_swiggy"])), (4, 4))

    def test_a_spelling_difference_is_listed_apart_not_counted(self):
        r = compare(menu(("Panner Tikka", 250)), menu(("Paneer Tikka", 280)), full=True)
        self.assertEqual((r["both"], r["differ"]), (0, []))
        self.assertEqual([(d["dish"], d["swiggy_name"], d["diff"]) for d in r["close"]], [("Panner Tikka", "Paneer Tikka", 30)])
        self.assertEqual((r["only_zomato"], r["only_swiggy"]), ([], []))

    def test_no_price_no_longer_showing_and_listed_twice(self):
        z = {**menu(("Tea", 50), ("Tea", 80), ("Soup", None)), "g": {"name": "Cake", "price": 100, "pending": {"gone": ["x", 1]}}}
        r = compare(z, menu(("Tea", 80), ("Soup", 90), ("Cake", 120)))
        self.assertEqual((r["both"], r["differ"]), (1, []))


    def test_offer_price_is_compared_apart_from_the_mrp(self):
        put = lambda n, p, offer=None: {"name": n, "price": p, "offer": offer}
        r = compare({"1": put("Soup", 200, 100), "2": put("Naan", 60), "3": put("Dal", 300, 150), "4": put("Roti", 40)},
                    {"1": put("Soup", 200), "2": put("Naan", 60), "3": put("Dal", 320, 150), "4": put("Roti", 50)})
        got = {d["dish"]: (d["diff"], d["zomato_offer"], d["swiggy_offer"], d["offer_diff"]) for d in r["differ"]}
        self.assertEqual(got, {"Soup": (0, 100, None, 100),    # same MRP, an offer on Zomato only
                               "Dal": (20, 150, 150, 0),       # another MRP, the same once the offers are on
                               "Roti": (10, None, None, None)})  # no offer on either


class Page(TestCase):
    def setUp(self):
        brand = Brand.objects.create(client=Client.objects.create(name="C"), name="Tandoor", industry=Industry.objects.first())
        make = lambda name: BrandOutlet.objects.create(brand=brand, outlet_name=name, area=name)
        self.both, self.one, unwatched = make("Both"), make("One"), make("Unwatched")
        for o in (self.both, self.one):
            MenuWatch.objects.create(outlet=o)
        put = lambda o, p, items: OutletMenu.objects.create(outlet=o, platform=p, checked_at=now(), items=items)
        put(self.both, "zomato", menu(("Ramen", 400), ("=Gyoza", 200)))
        put(self.both, "swiggy", menu(("Ramen", 450), ("=Gyoza", 180)))
        put(self.one, "zomato", menu(("Ramen", 400)))
        put(unwatched, "zomato", menu(("Ramen", 400)))
        self.brand, self.api = brand, APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))

    def test_overview_detail_and_excel(self):
        rows = self.api.get("/api/staff/menu-prices").json()["outlets"]
        self.assertEqual([(r["id"], r["both"], r["differ"], r["zomato_higher"], r["swiggy_higher"], r["offer_differ"], r["offers_read"]) for r in rows],
                         [(self.both.id, 2, 2, 1, 1, 0, False), (self.one.id, 0, 0, 0, 0, 0, False)])
        self.assertEqual(rows[1]["missing"], {"swiggy": "not listed"})
        d = self.api.get(f"/api/staff/menu-prices?outlet={self.both.id}").json()
        self.assertEqual([x["dish"] for x in d["differ"]], ["Ramen", "=Gyoza"])
        self.assertEqual(self.api.get("/api/staff/menu-prices?outlet=999999").status_code, 404)
        r = self.api.get(f"/api/staff/menu-prices/xlsx?brand={self.brand.id}")
        sheet = load_workbook(io.BytesIO(r.content))["Price differences"]
        self.assertEqual([[c.value for c in row][2:6] for row in sheet.iter_rows(min_row=2)], [["Ramen", 400, 450, 50], ["=Gyoza", 200, 180, -20]])
        self.assertEqual(sheet["C3"].data_type, "s")

    def test_only_staff(self):
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("client", password="x"))
        for path in ("menu-prices", "menu-prices/xlsx"):
            self.assertEqual(api.get(f"/api/staff/{path}").status_code, 403)
