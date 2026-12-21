import math
import random
from datetime import date, timedelta

from django.test import SimpleTestCase

from apps.insights import drivers
from apps.insights.ad_model import Day
from apps.insights.drivers import DriverDay

START = date(2026, 6, 1)


def panel(kind, n_series=50, n_days=45, seed=2):
    """kind 'views': spend lifts views and views lift orders (spend works only through views).
    kind 'direct': views are unrelated to spend; spend lifts orders itself.
    Discount always lifts orders; a week's weekday pattern is the same everywhere."""
    rnd = random.Random(seed)
    out = {}
    for i in range(n_series):
        size, vbase, m = rnd.uniform(15, 40), rnd.uniform(800, 2500), 300.0
        days = []
        for k in range(n_days):
            d = START + timedelta(days=k)
            spend = rnd.choice([0, 100, 200, 300, 500]) + rnd.uniform(-20, 20)
            spend = max(spend, 0.0)
            disc = rnd.uniform(0.05, 0.30)
            g = math.log1p(spend / m)
            wk = 1.15 if d.weekday() >= 5 else 1.0
            if kind == "views":
                views = vbase * (1 + 0.5 * g) * math.exp(rnd.gauss(0, 0.12))
                orders = size * (views / vbase) * (1 + 1.5 * (disc - 0.15)) * wk * math.exp(rnd.gauss(0, 0.08))
            else:
                views = vbase * math.exp(rnd.gauss(0, 0.12))
                orders = size * (1 + 0.35 * g) * (1 + 1.5 * (disc - 0.15)) * wk * math.exp(rnd.gauss(0, 0.08))
            days.append(DriverDay(d, orders, spend, views, disc, 4.2, 20.0, 0.0, 0.0, views * 0.2))
        out[("o", i)] = days
    return out


class CompareTests(SimpleTestCase):
    def test_drivers_beat_the_plain_average(self):
        c = drivers.compare(panel("views"))
        self.assertTrue(c["adds"]["drivers"])
        for h in drivers.WINDOWS:
            self.assertLess(c["windows"][h]["drivers"]["wape"], c["windows"][h]["baseline"]["wape"])

    def test_spend_that_works_through_views_adds_nothing_once_views_are_in(self):
        c = drivers.compare(panel("views"))
        self.assertTrue(c["adds"]["views"])
        self.assertFalse(c["adds"]["spend_beyond_views"])

    def test_spend_that_works_directly_is_seen_to_add(self):
        c = drivers.compare(panel("direct"))
        self.assertTrue(c["adds"]["spend"])
        self.assertFalse(c["adds"]["views"])

    def test_too_few_outlets_cannot_be_tested(self):
        c = drivers.compare(panel("views", n_series=8))
        self.assertTrue(all(r is None for res in c["windows"].values() for r in res.values()))
        self.assertIsNone(c["adds"]["drivers"])

    def test_full_fit_reads_the_discount_effect(self):
        ff = drivers.full_fit(panel("direct"))
        self.assertGreater(ff["inputs"]["discount"]["effect"], 0.5)
        self.assertGreater(ff["inputs"]["discount"]["t"], 4)

    def test_missing_inputs_are_filled_not_dropped(self):
        data = panel("views")
        for days in data.values():
            for d in days[:10]:
                d.discount = None
                d.rating = None
        self.assertIsNotNone(drivers.compare(data)["windows"][7]["all"])


class ChainTests(SimpleTestCase):
    def build(self, together):
        rnd = random.Random(4)
        total, ads = {}, {}
        for i in range(30):
            t, a = [], []
            for k in range(40):
                spend = max(0.0, rnd.choice([0, 100, 200, 300, 500]) + rnd.uniform(-20, 20))
                adv = 400 * math.log1p(spend / 300) * rnd.uniform(0.9, 1.1) + 30
                organic = 3000 * rnd.uniform(0.95, 1.05)
                tot = organic + adv if together else organic + 400 + rnd.uniform(-20, 20)
                day = START + timedelta(days=k)
                t.append(Day(day, tot, spend, 0.0))
                a.append(Day(day, adv, spend, 0.0))
            total[i], ads[i] = t, a
        return total, ads

    def test_extra_ad_views_that_are_new_views(self):
        ch = drivers.views_chain(*self.build(True))
        self.assertGreater(ch["per_ad_view"], 0.7)

    def test_extra_ad_views_that_are_not_new(self):
        ch = drivers.views_chain(*self.build(False))
        self.assertLess(ch["per_ad_view"], 0.3)


from django.test import TestCase  # noqa: E402


class DriversCommandTests(TestCase):
    def test_runs_end_to_end_and_reads_only(self):
        from io import StringIO

        from django.core.management import call_command
        from django.utils import timezone

        from apps.masters.models import Industry, Kpi
        from apps.metrics.models import MetricDaily
        from apps.outlets.models import Brand, BrandOutlet, Client
        from apps.stockouts.models import StockOut
        from apps.uptime.models import UptimeDaily

        client = Client.objects.create(name="C")
        brand = Brand.objects.create(client=client, name="B", industry=Industry.objects.first())
        codes = ["delivered_orders", "ad_spend", "impressions", "ad_impressions", "discount_given", "gross_revenue", "listing_rating", "avg_prep_time"]
        kpis = {k.code: k for k in Kpi.objects.filter(code__in=codes)}
        data = panel("views", n_series=18, n_days=40)
        for i, days in data.items():
            o = BrandOutlet.objects.create(brand=brand, outlet_name=f"O{i[1]}", area="A", city="X", address="a")
            for d in days:
                vals = {"delivered_orders": d.orders, "ad_spend": d.spend, "impressions": d.impressions, "ad_impressions": d.ad_views,
                        "discount_given": d.discount * 1000, "gross_revenue": 1000 - d.discount * 1000, "listing_rating": d.rating, "avg_prep_time": d.prep}
                for code, val in vals.items():
                    MetricDaily.objects.create(outlet=o, platform_id="zomato", kpi=kpis[code], metric_date=d.day, value=val)
                UptimeDaily.objects.create(outlet=o, platform_id="zomato", day=d.day, checks=10, online_checks=9)
            StockOut.objects.create(outlet=o, platform_id="zomato", item_name="x", log_date=days[5].day, first_detected_at=timezone.now(), last_detected_at=timezone.now(), downtime_minutes=120)
        before = MetricDaily.objects.count()
        out = StringIO()
        call_command("drivers_check", client=client.id, end=(START + timedelta(days=39)).isoformat(), stdout=out)
        text = out.getvalue()
        self.assertIn("HOW WELL EACH MODEL PREDICTED THE HIDDEN DAYS", text)
        self.assertIn("WHAT ADDS", text)
        self.assertIn("DO TOTAL VIEWS RISE WITH SPEND?", text)
        self.assertIn("suspicious: an extra ad view cannot bring more than one extra view", text)
        self.assertEqual(MetricDaily.objects.count(), before)
