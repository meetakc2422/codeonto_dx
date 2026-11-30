from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi, Platform
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client


class OutletTableTests(TestCase):
    """The page's totals broken down by outlet: one row per outlet, every KPI of the module as a column, with the period before."""

    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Funnel Brand", industry=Industry.objects.first())
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Alpha", city="Delhi")
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Beta", city="Pune")
        zomato = Platform.objects.get(code="zomato")
        imp, views = Kpi.objects.get(code="impressions"), Kpi.objects.get(code="menu_views")
        # period 20-21 Nov, the two days before it 18-19 Nov
        for outlet, now, before in ((cls.a, (1000, 800), (500, 500)), (cls.b, (300, 100), (400, 0))):
            for kpi, scale in ((imp, 1), (views, 0.1)):
                for day, v in zip((date(2026, 11, 20), date(2026, 11, 21)), now):
                    MetricDaily.objects.create(outlet=outlet, platform=zomato, kpi=kpi, metric_date=day, value=Decimal(v * scale))
                for day, v in zip((date(2026, 11, 18), date(2026, 11, 19)), before):
                    MetricDaily.objects.create(outlet=outlet, platform=zomato, kpi=kpi, metric_date=day, value=Decimal(v * scale))
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def get(self, **params):
        c = APIClient()
        c.force_authenticate(self.user)
        return c.get(f"/api/brands/{self.brand.id}/outlet-table", params)

    def test_one_row_per_outlet_with_every_kpi_and_the_period_before(self):
        r = self.get(module="marketplace_funnel", start="2026-11-20", end="2026-11-21")
        self.assertEqual(r.status_code, 200)
        names = {o["name"]: o for o in r.json()["outlets"]}
        self.assertEqual(set(names), {"Alpha", "Beta"})
        self.assertEqual(names["Alpha"]["values"]["impressions"]["value"], 1800.0)   # sum over the period
        self.assertEqual(names["Alpha"]["values"]["impressions"]["previous"], 1000.0)  # the two days before
        self.assertEqual(names["Beta"]["values"]["impressions"]["value"], 400.0)
        self.assertEqual(names["Beta"]["city"], "Pune")
        codes = [k["code"] for k in r.json()["kpis"]]
        self.assertEqual(codes[:2], ["impressions", "menu_views"])  # in the module's own order

    def test_one_outlet_filter_leaves_only_it(self):
        r = self.get(module="marketplace_funnel", start="2026-11-20", end="2026-11-21", outlet_id=self.a.id)
        self.assertEqual([o["name"] for o in r.json()["outlets"]], ["Alpha"])

    def test_the_module_is_required(self):
        self.assertEqual(self.get(start="2026-11-20", end="2026-11-21").status_code, 400)

    def test_outlets_with_no_figures_are_left_out(self):
        BrandOutlet.objects.create(brand=self.brand, outlet_name="Empty")
        r = self.get(module="marketplace_funnel", start="2026-11-20", end="2026-11-21")
        self.assertEqual(len(r.json()["outlets"]), 2)
