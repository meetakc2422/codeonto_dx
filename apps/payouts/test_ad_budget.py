from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from .ad_budget import project
from .models import AdBudget

THU = date(2026, 12, 10)  # that week starts Monday the 7th


def history(until: date, weekday=1000, weekend=3000):
    return {d: (weekend if d.weekday() >= 4 else weekday) for d in (until - timedelta(days=i) for i in range(35))}


class Projection(TestCase):
    def test_weekends_are_estimated_from_past_weekends(self):
        got = project(10000, history(THU - timedelta(days=1)), THU)
        self.assertEqual((got["spent"], got["projected"], got["status"]), (3000, 13000, "at_risk"))
        self.assertEqual(got["runs_out"], "2026-12-12")  # Saturday takes the total to 10,000

    def test_within_budget_and_already_over(self):
        daily = history(THU - timedelta(days=1))
        self.assertEqual(project(20000, daily, THU)["status"], "on_track")
        self.assertEqual(project(2500, daily, THU)["status"], "over")

    def test_one_real_day_only_warns_when_far_over(self):
        daily = history(date(2026, 12, 7))
        self.assertEqual(project(12000, daily, date(2026, 12, 8))["status"], "early")
        self.assertEqual(project(9000, daily, date(2026, 12, 8))["status"], "at_risk")

    def test_old_figures_are_not_guessed_from(self):
        got = project(5000, history(THU - timedelta(days=9)), THU)
        self.assertEqual((got["status"], got["projected"]), ("no_data", None))


class Api(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Budget Brand", industry=Industry.objects.first())
        z = ZomatoOutlet.objects.create(res_id="991", name="Z")
        self.outlet = BrandOutlet.objects.create(brand=self.brand, outlet_name="Saket", city="Delhi", zomato=z)
        kpi, _ = Kpi.objects.get_or_create(code="ad_spend", defaults={"name": "Ad spend"})
        today = timezone.localdate()
        MetricDaily.objects.bulk_create([MetricDaily(outlet=self.outlet, platform_id="zomato", kpi=kpi, metric_date=today - timedelta(days=i), value=500)
                                         for i in range(1, 30)])
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        self.url = f"/api/brands/{self.brand.id}/ads/budgets"

    def test_set_read_and_clear_a_budget(self):
        item = {"outlet_id": self.outlet.pk, "platform": "zomato", "amount": 100}
        self.assertEqual(self.api.post(self.url, {"items": [item]}, format="json").status_code, 200)
        row, = self.api.get(self.url).json()["rows"]
        self.assertEqual((row["platform"], row["budget"], row["projected"]), ("zomato", 100.0, 3500))
        self.api.post(self.url, {"items": [{**item, "amount": ""}]}, format="json")
        self.assertFalse(AdBudget.objects.exists())

    def test_bad_amounts_and_strangers_are_refused(self):
        item = {"outlet_id": self.outlet.pk, "platform": "zomato", "amount": -5}
        self.assertEqual(self.api.post(self.url, {"items": [item]}, format="json").status_code, 400)
        self.api.force_authenticate(get_user_model().objects.create_user("stranger", password="x"))
        self.assertIn(self.api.get(self.url).status_code, (403, 404))
