import math
import random
from datetime import date, timedelta

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.insights import ad_model
from apps.insights.ad_model import Day

START = date(2026, 6, 1)


def history(n=180, true_effect=12.0, noise=3.0, seed=1, flat=False, m=400.0):
    """Orders made from a known truth: 40 + effect * ln(1 + spend / m) + a weekend lift, plus noise."""
    rnd = random.Random(seed)
    days = []
    for i in range(n):
        d = START + timedelta(days=i)
        spend = 500.0 if flat else max(0.0, rnd.choice([0, 200, 400, 600, 800, 1000]) + rnd.uniform(-50, 50))
        orders = 40 + true_effect * math.log1p(spend / m) + (6 if d.weekday() >= 5 else 0) + rnd.gauss(0, noise)
        days.append(Day(d, orders, spend, 0.1))
    return days


class FitTests(SimpleTestCase):
    def test_it_finds_the_effect_that_was_put_in(self):
        f = ad_model.fit(history())
        self.assertEqual(f.verdict, "ok")
        self.assertAlmostEqual(f.effect, 12.0, delta=2.0)
        self.assertGreater(f.t, 5)

    def test_the_return_flattens(self):
        f = ad_model.fit(history())
        first, last = f.extra_orders(200), f.extra_orders(800) - f.extra_orders(600)
        self.assertGreater(first / 200, last / 200)

    def test_spend_for_a_target_and_back(self):
        f = ad_model.fit(history())
        need = f.avg_orders * 0.05
        extra = f.spend_for(need)
        self.assertIsNotNone(extra)
        self.assertAlmostEqual(f.extra_orders(extra), need, places=3)
        lo, hi = f.spend_for(need, 1.96), f.spend_for(need, -1.96)
        self.assertLess(lo, extra)
        self.assertTrue(hi is None or hi > extra)

    def test_it_refuses_to_go_past_the_spend_it_has_seen(self):
        f = ad_model.fit(history())
        self.assertIsNone(f.spend_for(f.avg_orders * 5))

    def test_flat_spend_cannot_be_judged(self):
        f = ad_model.fit(history(flat=True))
        self.assertIn("barely changed", f.verdict)

    def test_too_little_history(self):
        self.assertIn("not enough", ad_model.fit(history(n=30)).verdict)

    def test_no_real_effect_is_not_reported_as_one(self):
        f = ad_model.fit(history(true_effect=0.0, noise=6.0, seed=5))
        self.assertNotEqual(f.verdict, "ok")
        self.assertEqual(ad_model.trust(f), "none")

    def test_backtest_predicts_the_days_it_did_not_see(self):
        f = ad_model.fit(history())
        bt = f.backtest
        self.assertGreaterEqual(len(bt["folds"]), 2)
        self.assertLess(bt["mean_abs_total_error"], 0.05)
        self.assertTrue(bt["beats_naive"])
        self.assertEqual(ad_model.trust(f), "good")

    def test_trust_drops_when_the_model_does_not_beat_a_plain_average(self):
        f = ad_model.fit(history())
        f.backtest["beats_naive"] = False
        self.assertEqual(ad_model.trust(f), "low")

    def test_the_solver_handles_a_singular_matrix(self):
        self.assertIsNone(ad_model._solve([[1, 2], [2, 4]], [1, 2]))


class CommandTests(TestCase):
    def test_runs_end_to_end_on_a_client_and_changes_nothing(self):
        from apps.masters.models import Industry, Kpi
        from apps.metrics.models import MetricDaily
        from apps.outlets.models import Brand, BrandOutlet, Client
        from io import StringIO
        client = Client.objects.create(name="C")
        brand = Brand.objects.create(client=client, name="B", industry=Industry.objects.first())
        o = BrandOutlet.objects.create(brand=brand, outlet_name="O1", area="A", city="X", address="a")
        kpis = {k.code: k for k in Kpi.objects.filter(code__in=["delivered_orders", "ad_spend", "discount_given", "gross_revenue"])}
        for d in history():
            for code, val in (("delivered_orders", d.orders), ("ad_spend", d.spend), ("gross_revenue", d.orders * 300), ("discount_given", d.orders * 30)):
                MetricDaily.objects.create(outlet=o, platform_id="zomato", kpi=kpis[code], metric_date=d.day, value=val)
        before = MetricDaily.objects.count()
        out = StringIO()
        call_command("ad_whatif", client=client.id, target=5, end=(START + timedelta(days=179)).isoformat(), stdout=out)
        text = out.getvalue()
        self.assertIn("OUTLETS WITH AN ANSWER", text)
        self.assertIn("B · O1 · zomato", text)
        self.assertIn("trust", text)
        self.assertEqual(MetricDaily.objects.count(), before)
