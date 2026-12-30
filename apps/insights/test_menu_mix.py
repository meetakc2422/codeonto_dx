import io
import zipfile
from datetime import date, datetime, timedelta, timezone

from django.contrib.auth import get_user_model
from django.test import TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.orders.models import OrderLine
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser, SwiggyOutlet, ZomatoOutlet

from .models import ItemSalesDaily

DAY = date.today() - timedelta(days=5)
User = get_user_model()


class MenuMixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_row = Client.objects.create(name="T")
        cls.brand = Brand.objects.create(client=cls.client_row, name="Mix Brand", industry=Industry.objects.get(code="restaurant"))
        make = lambda n: BrandOutlet.objects.create(brand=cls.brand, outlet_name=n, zomato=ZomatoOutlet.objects.create(res_id=f"9{len(n)}1", client=cls.client_row),
                                                    swiggy=SwiggyOutlet.objects.create(swiggy_id=f"9{len(n)}2", client=cls.client_row))
        cls.a, cls.b = make("Noida"), make("Gurgaon")
        sale = lambda o, name, q, price, orders, day=DAY, cat="Burgers": ItemSalesDaily.objects.create(outlet=o, platform_id="zomato", item_name=name, category=cat, day=day, quantity=q, unit_price=price, orders=orders)
        sale(cls.a, "Veg Burger", 6, 100, 5)
        sale(cls.b, "veg  burger", 2, 150, 2)  # the same item, spelled a little differently
        sale(cls.a, "=Fries", 2, 50, 2, cat="Sides")
        sale(cls.a, "Unsold", 0, 50, 0)
        sale(cls.a, "Veg Burger", 99, 100, 9, day=date.today())  # today is still filling in
        cls.n = 0

        def line(o, item, qty, status="Delivered", platform="swiggy", order=None):
            cls.n += 1
            OrderLine.objects.create(outlet=o, platform_id=platform, order_id=order or f"o{cls.n}", placed_at=datetime.now(timezone.utc), order_date=DAY, status=status, item_name=item, quantity=qty)
        line(cls.a, "Veg Burger", 3, order="s1")
        line(cls.a, "Coke", 1, order="s1")
        line(cls.b, "Veg Burger", 1)
        line(cls.b, "Veg Burger", 50, status="Cancelled")
        line(cls.b, "Veg Burger", 50, platform="zomato")  # Zomato comes from its own report, not from here
        cls.owner = User.objects.create_user("owner", password="x")
        ClientUser.objects.create(user=cls.owner, client=cls.client_row, role="admin")
        cls.staff = User.objects.create_user("staff", password="x", is_staff=True)

    def get(self, tail="menu-mix", user=None, **q):
        api = APIClient()
        api.force_login(user or self.owner)
        return api.get(f"/api/brands/{self.brand.pk}/{tail}", {"start": DAY.isoformat(), "end": DAY.isoformat(), **q})

    def test_items_are_added_up_per_app(self):
        z, s = self.get().json()["apps"]
        self.assertEqual([(i["name"], i["category"], i["units"], i["units_pct"], i["orders"], i["sales"], i["outlets"]) for i in z["items"]],
                         [("Veg Burger", "Burgers", 8, 80.0, 7, 900, 2), ("=Fries", "Sides", 2, 20.0, 2, 100, 1)])
        self.assertEqual((z["units"], z["sales"], z["items"][0]["sales_pct"]), (10, 1000, 90.0))
        self.assertEqual([(i["name"], i["units"], i["orders"], i["sales"]) for i in s["items"]], [("Veg Burger", 4, 2, None), ("Coke", 1, 1, None)])  # not the cancelled one, and no guessed ₹
        self.assertEqual([a["missing_text"] for a in (z, s)], ["", ""])

    def test_platform_outlet_and_today(self):
        self.assertEqual([a["code"] for a in self.get(platform="swiggy").json()["apps"]], ["swiggy"])
        self.assertEqual(self.get(platform="zomato", outlet_id=self.b.pk).json()["apps"][0]["units"], 2)
        t = date.today().isoformat()
        d = self.get(end=t).json()
        self.assertEqual((d["today_left_out"], d["apps"][0]["units"]), (True, 10))
        self.assertEqual(self.get(start=t, end=t).json()["apps"], [])
        self.assertEqual(self.get(start="x").status_code, 400)

    def test_missing_days_are_said(self):
        MetricDaily.objects.create(outlet=self.b, kpi=Kpi.objects.get(code="delivered_orders"), platform_id="zomato", metric_date=DAY, value=4)
        ItemSalesDaily.objects.filter(outlet=self.b).delete()  # orders that day, but no items came
        z = self.get(platform="zomato", start=(DAY - timedelta(days=1)).isoformat()).json()["apps"][0]
        self.assertEqual((z["missing"]["days"], [(o["name"], o["days"]) for o in z["missing"]["outlets"]]), (1, [("Gurgaon", 1)]))
        self.assertIn("not in the figures", z["missing_text"])

    def test_excel_and_the_client_report_hold_the_same_figures(self):
        own = load_workbook(io.BytesIO(self.get("menu-mix/xlsx").content))
        self.assertEqual(own.sheetnames, ["Menu mix Zomato", "Menu mix Swiggy", "Menu mix by outlet"])
        rep = load_workbook(io.BytesIO(self.get("report/xlsx").content))
        cells = lambda wb, name: [r for r in wb[name].iter_rows(values_only=True)]
        for name in own.sheetnames:
            self.assertEqual(cells(own, name), cells(rep, name))
        self.assertIn(("Total", None, None, 10, 100, None, 1000, 100), cells(own, "Menu mix Zomato"))
        self.assertIn(("Gurgaon", "Zomato", "veg  burger", "Burgers", 2, 100, 2, 300, 100), cells(own, "Menu mix by outlet"))
        raw = zipfile.ZipFile(io.BytesIO(self.get("menu-mix/xlsx").content))
        self.assertFalse(any(b"<f>" in raw.read(n) for n in raw.namelist() if "worksheets/" in n))  # "=Fries" is a name, not a formula
        left_out = load_workbook(io.BytesIO(self.get("report/xlsx", modules="overall").content))
        self.assertFalse([n for n in left_out.sheetnames if n.startswith("Menu mix")])
        self.assertEqual(self.get("report/pdf").status_code, 200)

    def test_hidden_for_a_client(self):
        for pages in (["menu_mix"], ["marketplace_sales"]):
            Client.objects.filter(pk=self.client_row.pk).update(hidden_pages=pages)
            self.assertEqual([self.get(t).status_code for t in ("menu-mix", "menu-mix/xlsx")], [403, 403])
            self.assertEqual(self.get(user=self.staff).status_code, 200)
        Client.objects.filter(pk=self.client_row.pk).update(hidden_pages=["menu_mix"])
        keys = [m["key"] for m in self.get("report", check=1).json()["modules"]]
        self.assertNotIn("menu_mix", keys)
        self.assertIn("overview", keys)  # hiding this page takes nothing else away
        self.assertFalse([n for n in load_workbook(io.BytesIO(self.get("report/xlsx").content)).sheetnames if n.startswith("Menu mix")])
        other = User.objects.create_user("other", password="x")
        ClientUser.objects.create(user=other, client=Client.objects.create(name="Other"), role="admin")
        self.assertEqual(self.get(user=other).status_code, 404)
