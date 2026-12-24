from datetime import date

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client


class ZomatoNetSalesTests(TestCase):
    """Zomato's Sales is already after its discount (checked against its order totals), so it counts as net revenue as it is, without changing totals that add gross and net."""

    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Net Brand", industry=Industry.objects.first())
        outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Alpha", city="Delhi")
        for platform, code, value in (("zomato", "gross_revenue", 1000), ("zomato", "discount_given", 150), ("swiggy", "net_revenue", 500)):
            MetricDaily.objects.create(outlet=outlet, platform_id=platform, kpi=Kpi.objects.get(code=code), metric_date=date(2026, 11, 20), value=value)
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def get(self, path, **params):
        cache.clear()
        c = APIClient()
        c.force_authenticate(self.user)
        return c.get(f"/api/brands/{self.brand.id}/{path}", {"start": "2026-11-20", "end": "2026-11-20", **params}).json()

    def values(self, **params):
        return {k["code"]: k for k in self.get("kpis", **params)["kpis"]}

    def test_sales_tab_adds_zomato_estimate(self):
        k = self.values(module="marketplace_sales")
        self.assertEqual(k["net_revenue"]["value"], 1500)
        self.assertEqual(k["net_revenue"]["platforms"], ["swiggy", "zomato"])
        self.assertNotIn("gross_revenue", k)                          # the same number as Zomato's net: not listed twice
        self.assertEqual(k["gross_sales"]["value"], 1150 + 500)       # Zomato 1000 + its 150 discount; Swiggy 500 (no discount in this data)
        self.assertEqual(k["gross_sales"]["platforms"], ["swiggy", "zomato"])
        self.assertEqual(self.get("kpis/net_revenue/trend", platform="zomato")[0]["value"], 1000)

    def test_home_totals_are_unchanged(self):
        k = self.values()
        self.assertEqual(k["net_revenue"]["value"], 500)

    def test_discount_share_of_all_sales(self):
        MetricDaily.objects.create(outlet=self.brand.outlets.get(), platform_id="zomato", kpi=Kpi.objects.get(code="discount_pct_revenue"),
                                   metric_date=date(2026, 11, 20), value=30)
        k = self.values(module="marketplace_discounts")
        self.assertAlmostEqual(k["discount_pct_sales"]["value"], 100 * 150 / 1150, places=3)  # 150 of the 1150 before discounts (Sales 1000 is after them)
        self.assertEqual(k["discount_pct_revenue"]["value"], 30)
        self.assertEqual(k["discount_pct_sales"]["platforms"], ["zomato"])
        self.assertAlmostEqual(self.get("kpis/discount_pct_sales/trend")[0]["value"], 100 * 150 / 1150, places=3)
