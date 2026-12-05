from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser, ZomatoOutlet

from .ad_budget import facts_only, past_week, project
from .models import AdBudget, AdBudgetHistory

THU = date(2026, 12, 10)  # that week starts Monday the 7th


def history(until: date, weekday=1000, weekend=3000):
    return {d: (weekend if d.weekday() >= 4 else weekday) for d in (until - timedelta(days=i) for i in range(35))}


class Projection(TestCase):
    def test_the_rest_of_the_week_uses_the_last_seven_days_average(self):
        got = project(10000, history(THU - timedelta(days=1)), THU)  # last 7 days: 13,000, so 1,857 a day for 4 days
        self.assertEqual((got["spent"], got["projected"], got["status"]), (3000, 10429, "at_risk"))
        self.assertEqual(got["runs_out"], "2026-12-13")

    def test_actual_spend_comes_before_any_forecast(self):
        daily = history(THU - timedelta(days=1))
        self.assertEqual(project(20000, daily, THU)["status"], "on_track")
        self.assertEqual(project(3500, daily, THU)["status"], "near")  # 3,000 of 3,500 is over 80%
        self.assertEqual(project(2500, daily, THU)["status"], "over")

    def test_before_wednesdays_figures_only_a_big_overshoot_warns(self):
        daily = history(date(2026, 12, 8))  # Monday and Tuesday in; forecast 11,286
        self.assertEqual(project(11000, daily, date(2026, 12, 9))["status"], "early")
        self.assertEqual(project(9000, daily, date(2026, 12, 9))["status"], "at_risk")

    def test_client_logins_get_no_forecast(self):
        got = facts_only(project(10000, history(THU - timedelta(days=1)), THU))
        self.assertEqual((got["spent"], got["projected"], got["runs_out"], got["status"]), (3000, None, None, "within"))

    def test_old_figures_are_not_guessed_from(self):
        got = project(5000, history(THU - timedelta(days=9)), THU)
        self.assertEqual((got["status"], got["projected"]), ("no_data", None))


class PastWeeks(TestCase):
    def test_over_is_certain_but_within_needs_all_seven_days(self):
        monday = date(2026, 11, 23)
        week = {monday + timedelta(days=i): 1000 for i in range(7)}
        five = dict(list(week.items())[:5])
        self.assertEqual([past_week(b, d, monday)["status"] for b, d in ((8000, week), (6000, week), (8000, five), (4000, five), (None, week), (8000, {}))],
                         ["within", "over", "incomplete", "over", "none", "no_data"])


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

    def test_daily_spend_by_platform(self):
        today = timezone.localdate()
        got = self.api.get(f"/api/brands/{self.brand.id}/ads/daily", {"start": today - timedelta(days=3), "end": today}).json()["days"]
        self.assertEqual([d["day"] for d in got], [str(today - timedelta(days=i)) for i in (3, 2, 1)])
        self.assertEqual(got[-1]["zomato"], {"spend": 500, "outlets": 1})

    def test_past_weeks_use_the_budget_set_at_the_time(self):
        monday = timezone.localdate() - timedelta(days=timezone.localdate().weekday())
        for weeks_ago, amount in ((3, 3000), (1, 4000)):
            AdBudgetHistory.objects.create(outlet=self.outlet, platform_id="zomato", week_start=monday - timedelta(weeks=weeks_ago), weekly_amount=amount)
        self.api.post(self.url, {"items": [{"outlet_id": self.outlet.pk, "platform": "zomato", "amount": 9000}]}, format="json")  # this week only
        row, = self.api.get(self.url + "/history").json()["rows"]
        self.assertEqual([w["budget"] for w in row["weeks"][:4]], [4000, 3000, 3000, None])
        self.assertEqual((row["weeks"][0]["spent"], row["weeks"][0]["status"]), (3500, "within"))
        self.assertEqual(AdBudgetHistory.objects.get(week_start=monday).weekly_amount, 9000)

    def test_only_staff_and_client_admins_get_budgets(self):
        for role, code in (("admin", 200), ("manager", 403), ("viewer", 403)):  # a manager with no outlets does not even see the brand
            user = get_user_model().objects.create_user(role, password="x")
            ClientUser.objects.create(user=user, client=self.brand.client, role=role)
            self.api.force_authenticate(user)
            with mock.patch("apps.payouts.ad_budget.require_module"):
                got = self.api.get(self.url).status_code
                self.assertTrue(got == code or (role == "manager" and got == 404), (role, got))

    def test_bad_amounts_and_strangers_are_refused(self):
        item = {"outlet_id": self.outlet.pk, "platform": "zomato", "amount": -5}
        self.assertEqual(self.api.post(self.url, {"items": [item]}, format="json").status_code, 400)
        self.api.force_authenticate(get_user_model().objects.create_user("stranger", password="x"))
        self.assertIn(self.api.get(self.url).status_code, (403, 404))
