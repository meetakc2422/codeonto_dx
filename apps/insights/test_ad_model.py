import math
import random
from datetime import date, timedelta

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.insights import ad_model
from apps.insights.ad_model import AdDay, Day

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


def panel(n_series=30, n_days=40, effect=0.15, seed=3, shock=0.0):
    """Orders from a known truth: each outlet its own size, orders up `effect` per unit of ln(1 + spend / m), a shared day-by-day demand
    shock that also pushes spend up (the confounder), and noise."""
    rnd = random.Random(seed)
    shocks = [rnd.gauss(0, 0.08) for _ in range(n_days)]
    out = {}
    for i in range(n_series):
        size, m = rnd.uniform(15, 80), rnd.uniform(200, 600)
        days = []
        for k in range(n_days):
            spend = max(0.0, rnd.choice([0, 200, 400, 600, 800]) * (1 + shock * shocks[k] * 10) + rnd.uniform(-40, 40))
            orders = size * (1 + effect * math.log1p(spend / m) + shocks[k] + rnd.gauss(0, 0.05))
            days.append(Day(START + timedelta(days=k), orders, spend, 0.1))
        out[("o", i)] = days
    return out


class PooledTests(SimpleTestCase):
    def test_it_finds_the_shared_effect(self):
        p = ad_model.fit_pooled(panel())
        self.assertEqual(p.verdict, "ok")
        self.assertAlmostEqual(p.effect, 0.15, delta=0.04)
        self.assertGreater(p.t, 4)

    def test_a_demand_shock_that_also_moves_spend_does_not_fool_it(self):
        p = ad_model.fit_pooled(panel(effect=0.0, shock=1.0, seed=8))
        self.assertLess(abs(p.effect), 0.06)

    def test_no_effect_is_not_called_one(self):
        p = ad_model.fit_pooled(panel(effect=0.0, seed=11))
        self.assertNotEqual((p.verdict, p.t > 2 and p.effect > 0), ("ok", True))

    def test_gain_and_spend_for_agree(self):
        p = ad_model.fit_pooled(panel())
        s = p.series[0]
        need = 0.03
        extra = p.spend_for(s, need)
        self.assertIsNotNone(extra)
        self.assertAlmostEqual(p.gain(s, extra), need, places=4)

    def test_backtest_says_whether_spend_helps(self):
        bt = ad_model.fit_pooled(panel(n_days=45)).backtest
        self.assertTrue(bt["spend_helps"])
        self.assertTrue(bt["beats_naive"])
        self.assertLess(abs(bt["total_error"]), 0.1)

    def test_too_few_outlets(self):
        p = ad_model.fit_pooled(panel(n_series=5))
        self.assertIn("only 5", p.verdict)

    def test_short_flat_series_are_left_out(self):
        data = panel(n_series=20)
        data[("flat", 1)] = [Day(START + timedelta(days=k), 30, 500.0, 0.1) for k in range(40)]
        self.assertEqual(ad_model.fit_pooled(data).n_series, 20)


def panel_timing(kind, n_series=30, n_days=60, seed=4):
    """kind 'demand': one demand level that drifts day to day drives both orders and spend (spend follows orders).
    kind 'delay': spend is random and only yesterday's spend lifts orders."""
    rnd = random.Random(seed)
    out = {}
    for i in range(n_series):
        size, m = rnd.uniform(20, 80), 400.0
        level, spend_prev, days = 0.0, 0.0, []
        for k in range(n_days):
            level = 0.7 * level + rnd.gauss(0, 0.1)
            if kind == "demand":
                spend = max(0.0, 400 * (1 + 4 * level) + rnd.uniform(-60, 60))
                orders = size * (1 + level + rnd.gauss(0, 0.04))
            else:
                spend = rnd.choice([0, 200, 400, 600, 800]) + rnd.uniform(-40, 40)
                orders = size * (1 + 0.2 * math.log1p(spend_prev / m) + rnd.gauss(0, 0.04))
            days.append(Day(START + timedelta(days=k), orders, spend, 0.1))
            spend_prev = spend
        out[("o", i)] = days
    return out


class TimingTests(SimpleTestCase):
    def test_spend_that_follows_demand_is_called_mechanical(self):
        lc = ad_model.lag_check(panel_timing("demand"))
        self.assertGreater(lc["lead_t"], 2)
        self.assertTrue(lc["verdict"].startswith("mechanical"))

    def test_a_real_delayed_effect_is_found_and_tomorrow_does_not_explain_it(self):
        lc = ad_model.lag_check(panel_timing("delay"))
        self.assertGreater(lc["lag_t"], 4)
        self.assertLess(abs(lc["lead_t"]), 2)
        self.assertTrue(lc["verdict"].startswith("a delayed effect"))

    def test_it_is_part_of_the_pooled_fit(self):
        self.assertIsNotNone(ad_model.fit_pooled(panel_timing("delay")).lag_check)


def ad_panel(billing="views", n_series=30, n_days=45, seed=6):
    """Ad figures from a known truth: views rise with spend but flatten; credited orders are views x a conversion rate."""
    rnd = random.Random(seed)
    out = {}
    for i in range(n_series):
        days = []
        for k in range(n_days):
            spend = rnd.choice([100, 200, 300, 400, 600]) + rnd.uniform(-20, 20)
            views = 2500 * (spend / 300) ** 0.6 * rnd.uniform(0.9, 1.1)
            orders = views * rnd.uniform(0.004, 0.012)
            if billing == "order":
                spend = orders * 60 * rnd.uniform(0.97, 1.03)
            days.append(AdDay(START + timedelta(days=k), spend, views, orders, orders * 280))
        out[("o", i)] = days
    return out


class CreditedTests(SimpleTestCase):
    def test_views_and_orders_rise_with_spend(self):
        fits = ad_model.fit_credited(ad_panel())
        self.assertEqual(fits["impressions"].verdict, "ok")
        self.assertGreater(fits["impressions"].t, 5)

    def test_extra_orders_cost_more_than_the_average_when_returns_fall(self):
        data = ad_panel()
        p = ad_model.fit_credited(data)["orders"]
        self.assertEqual(p.verdict, "ok")
        cpo = ad_model.cost_per_order(p, data)
        self.assertGreater(cpo["extra"], cpo["average"])

    def test_billing_by_views_is_recognised(self):
        # views-billed: make cost per 1,000 views steady
        rnd = random.Random(2)
        data = {}
        for i in range(20):
            days = []
            for k in range(40):
                views = rnd.uniform(1500, 4000)
                days.append(AdDay(START + timedelta(days=k), views * 0.1, views, views * rnd.uniform(0.002, 0.02), 0))
            data[i] = days
        bc = ad_model.billing_check(data)
        self.assertTrue(bc["verdict"].startswith("spend looks billed by views"))

    def test_billing_per_order_is_recognised(self):
        bc = ad_model.billing_check(ad_panel(billing="order"))
        self.assertTrue(bc["verdict"].startswith("spend looks billed per order"))

    def test_days_without_the_outcome_are_skipped(self):
        data = ad_panel()
        data[("o", 0)][0].orders = None
        self.assertEqual(len(ad_model.outcome_series(data, "orders")[("o", 0)]), 44)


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
