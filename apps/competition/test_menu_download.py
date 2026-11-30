from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from .models import MarketRestaurant

ITEMS = [
    {"id": 1, "name": "Cheese Straw Pouch (130 gm)", "section": "Bakery", "category": "Snacks", "price": 350, "offer_price": 300, "offer_text": "Flat 50% off", "min_price": 350,
     "max_price": 350, "veg": True, "tags": ["Bestseller"], "reorder_score": 0.42, "popularity": 0.8, "in_stock": True, "has_photo": True, "image": "https://example.test/a.jpg", "desc": "Crisp"},
    {"id": 2, "name": "Double Chocolate Decadence", "section": "Desserts", "category": "Cakes", "price": 600, "min_price": 600, "max_price": 900, "veg": True,
     "tags": [], "reorder_score": None, "popularity": None, "in_stock": False, "has_photo": False, "image": "", "desc": ""},
]


class MenuDownloadTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Us", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=brand, outlet_name="Main", city="Delhi")
        cls.brand = brand
        cls.rest = MarketRestaurant.objects.create(platform="zomato", res_id="555", name="The Coco Company", rating=4.0, votes="3.5K+", items=ITEMS,
                                                   offers=[{"text": "FLAT ₹100 OFF ABOVE ₹499", "code": "FLAT100"}], info={"cost_text": "₹400 for two", "cuisines": ["Desserts"]})
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def get(self, res_id="555", **params):
        c = APIClient()
        c.force_authenticate(self.user)
        return c.get(f"/api/brands/{self.brand.id}/competition/{self.outlet.id}/zomato/restaurants/{res_id}/menu-export", params)

    def test_excel_has_every_item_with_its_prices_and_a_summary(self):
        from openpyxl import load_workbook
        r = self.get()
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Menu", "Summary", "Offers"])
        menu = list(wb["Menu"].iter_rows(values_only=True))
        self.assertEqual(menu[0][:6], ("Section", "Category", "Item", "Dish type", "Price (₹)", "Offer price (₹)"))
        self.assertEqual(len(menu), 3)
        cheese = next(x for x in menu if x[2].startswith("Cheese"))
        self.assertEqual((cheese[4], cheese[5], cheese[9], cheese[10], cheese[11], cheese[12]), (350, 300, "Veg", "Yes", "Yes", "https://example.test/a.jpg"))
        cake = next(x for x in menu if x[2].startswith("Double"))
        self.assertEqual((cake[10], cake[11]), ("No", "No"))  # out of stock, no photo
        summary = dict((a, b) for a, b in wb["Summary"].iter_rows(min_row=2, values_only=True))
        self.assertEqual(summary["Restaurant"], "The Coco Company")
        self.assertEqual(summary["Items"], 2)
        self.assertEqual(wb["Offers"]["A2"].value, "FLAT ₹100 OFF ABOVE ₹499")

    def test_the_file_name_carries_the_restaurant(self):
        self.assertIn("The Coco Company".replace(" ", ""), self.get()["Content-Disposition"].replace(" ", "").replace("-", ""))

    def test_csv_option(self):
        r = self.get(**{"as": "csv"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r["Content-Type"])
        text = r.content.decode("utf-8-sig")
        self.assertTrue(text.startswith("Section,Category,Item"))
        self.assertIn("Cheese Straw Pouch (130 gm)", text)

    def test_a_menu_that_was_never_read_is_a_plain_404(self):
        self.assertEqual(self.get(res_id="999").status_code, 404)
