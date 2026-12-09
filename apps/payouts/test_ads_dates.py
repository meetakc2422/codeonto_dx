from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client


class AdsChosenDaysTests(TestCase):
    """The Ads page counts only the days picked, from the business reports."""

    def test_totals_use_only_the_chosen_days(self):
        brand = Brand.objects.create(client=Client.objects.create(name="T"), name="B", industry=Industry.objects.first())
        outlet = BrandOutlet.objects.create(brand=brand, outlet_name="Alpha")
        for day, ads in ((date(2026, 10, 31), 70), (date(2026, 11, 1), 100), (date(2026, 11, 30), 50), (date(2026, 12, 1), 90)):
            for platform, code, value in (("zomato", "ad_spend", ads), ("zomato", "gross_revenue", 1000), ("zomato", "delivered_orders", 5)):
                MetricDaily.objects.create(outlet=outlet, platform_id=platform, kpi=Kpi.objects.get(code=code), metric_date=day, value=value)
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        got = api.get(f"/api/brands/{brand.id}/ads/performance", {"start": "2026-11-01", "end": "2026-11-30"}).json()["totals"]
        self.assertEqual((got["ads"], got["order_value"], got["orders"], got["ad_pct"]), (150, 2000, 10, 7.5))
