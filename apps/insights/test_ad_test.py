import os
import random
import tempfile
from datetime import date, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.insights import ad_test

START = date(2026, 7, 6)


def features(n=60, seed=1):
    rnd = random.Random(seed)
    return {i: {"name": f"O{i}", "city": rnd.choice(["Delhi", "Noida", "Pune"]), "orders": rnd.uniform(1, 6), "spend": rnd.uniform(50, 500),
                "discount": rnd.uniform(0.05, 0.3), "days": 28, "spend_days": 25} for i in range(n)}


def planned(n_pairs=40, seed=7, dose=100.0):
    ok = ad_test.eligible(features())
    return ad_test.make_plan({"id": 1, "name": "C"}, "zomato", START, 21, dose, seed, ad_test.pick_pairs(ok, n_pairs, seed))


def figures(plan, effect=0.0, spend_rise=None, noise=0.25, seed=3, lam=2.0, mult=0.0):
    """Daily figures for every outlet in the plan: 28 days before and the test days; treated outlets get `effect` extra orders a day and
    `spend_rise` (default the dose) extra spend during the test."""
    rnd = random.Random(seed)
    rise_all = spend_rise
    pre0, end = START - timedelta(days=plan["baseline_days"]), date.fromisoformat(plan["end"])
    data = {"orders": {}, "ad_spend": {}, "sales": {}}
    for p in plan["pairs"]:
        for side in ("treated", "control"):
            oid = p[side]["id"]
            size = rnd.uniform(0.8, 1.2) * lam
            rise = p["treated"].get("dose", plan["dose"]) if rise_all is None else rise_all
            for m in data:
                data[m][oid] = {}
            d = pre0
            while d <= end:
                test = d >= START
                lift = (effect + mult * size) if side == "treated" and test else 0.0
                data["orders"][oid][d] = max(0.0, size + lift + rnd.gauss(0, noise * size ** 0.5))
                data["ad_spend"][oid][d] = 200 + (rise if side == "treated" and test else 0.0)
                data["sales"][oid][d] = data["orders"][oid][d] * 400
                d += timedelta(days=1)
    return data


class PickerTests(SimpleTestCase):
    def test_nobody_twice_and_pairs_are_close(self):
        ok = ad_test.eligible(features())
        pairs = ad_test.pick_pairs(ok, 20, 5)
        ids = [p[s]["id"] for p in pairs for s in ("treated", "control")]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(pairs), 20)
        self.assertEqual(pairs, sorted(pairs, key=lambda p: p["distance"]))

    def test_same_seed_same_plan_other_seed_other_flips(self):
        ok = ad_test.eligible(features())
        a, b, c = ad_test.pick_pairs(ok, 20, 5), ad_test.pick_pairs(ok, 20, 5), ad_test.pick_pairs(ok, 20, 6)
        self.assertEqual(a, b)
        self.assertNotEqual([p["treated"]["id"] for p in a], [p["treated"]["id"] for p in c])

    def test_the_two_groups_come_out_alike(self):
        bal = ad_test.balance(planned()["pairs"])
        self.assertAlmostEqual(bal["orders"]["treated"], bal["orders"]["control"], delta=0.25)
        self.assertAlmostEqual(bal["spend"]["treated"], bal["spend"]["control"], delta=40)

    def test_the_coin_is_fair_over_many_pairs(self):
        ok = ad_test.eligible(features(n=200))
        pairs = ad_test.pick_pairs(ok, 100, 9)
        first = sum(1 for p in pairs if p["treated"]["id"] < p["control"]["id"])
        self.assertTrue(30 < first < 70)

    def test_outlets_with_too_little_history_or_excluded_do_not_join(self):
        f = features(10)
        f[0]["days"] = 5
        f[1]["spend_days"] = 3
        f[2]["orders"] = 0.1
        self.assertEqual({o["id"] for o in ad_test.eligible(f, exclude={3})}, {4, 5, 6, 7, 8, 9})

    def test_the_same_city_is_preferred(self):
        f = {0: {"name": "a", "city": "X", "orders": 2, "spend": 100, "discount": 0.1, "days": 28, "spend_days": 28},
             1: {"name": "b", "city": "Y", "orders": 2, "spend": 100, "discount": 0.1, "days": 28, "spend_days": 28},
             2: {"name": "c", "city": "X", "orders": 2.4, "spend": 130, "discount": 0.12, "days": 28, "spend_days": 28},
             3: {"name": "d", "city": "Y", "orders": 2.4, "spend": 130, "discount": 0.12, "days": 28, "spend_days": 28}}
        pairs = ad_test.pick_pairs(ad_test.eligible(f), 2, 1)
        for p in pairs:
            self.assertEqual(p["treated"]["city"], p["control"]["city"])


class DoseTests(SimpleTestCase):
    def test_a_share_of_each_budget_rounded_with_a_floor(self):
        pairs = [{"treated": {"spend": 96.0}}, {"treated": {"spend": 972.0}}, {"treated": {"spend": 40.0}}]
        avg = ad_test.assign_doses(pairs, 50.0, None)
        self.assertEqual([p["treated"]["dose"] for p in pairs], [50.0, 490.0, 50.0])
        self.assertAlmostEqual(avg, 196.67, places=1)

    def test_a_flat_dose(self):
        pairs = [{"treated": {"spend": 96.0}}, {"treated": {"spend": 972.0}}]
        ad_test.assign_doses(pairs, None, 100.0)
        self.assertEqual([p["treated"]["dose"] for p in pairs], [100.0, 100.0])

    def test_compliance_is_judged_against_each_outlets_own_dose(self):
        plan = planned()
        ad_test.assign_doses(plan["pairs"], 50.0, None)
        plan["dose"] = 150.0
        res = ad_test.analyse(plan, figures(plan, effect=0.3))
        self.assertTrue(res["compliance"]["ok"])
        self.assertAlmostEqual(res["compliance"]["extra_spend"], res["compliance"]["dose"], delta=1)


class MatchTests(SimpleTestCase):
    def one(self, i, orders, spend):
        return {"id": i, "name": f"O{i}", "city": "X", "orders": orders, "spend": spend, "discount": 0.1, "days": 28, "spend_days": 28}

    def test_a_poor_match_is_left_out_rather_than_forced(self):
        outlets = [self.one(0, 2.0, 200), self.one(1, 2.1, 210), self.one(2, 5.0, 700), self.one(3, 2.0, 200)]
        pairs = ad_test.pick_pairs(outlets, 5, 1)
        used = {p[s]["id"] for p in pairs for s in ("treated", "control")}
        self.assertNotIn(2, used)
        self.assertEqual(len(pairs), 1)

    def test_swapping_partners_can_beat_the_first_greedy_choice(self):
        # greedy pairs (1,2) first (closest) and strands 0 and 3 far apart; the swap pairs (0,1) and (2,3) instead
        outlets = [self.one(0, 2.0, 200), self.one(1, 2.5, 250), self.one(2, 2.6, 260), self.one(3, 3.2, 320)]
        pairs = ad_test.pick_pairs(outlets, 2, 1)
        got = sorted(sorted((p["treated"]["id"], p["control"]["id"])) for p in pairs)
        self.assertEqual(got, [[0, 1], [2, 3]])

    def test_every_pair_is_inside_the_limits(self):
        for p in ad_test.pick_pairs(ad_test.eligible(features()), 30, 4):
            self.assertTrue(ad_test.acceptable(p["treated"], p["control"]))


class AnalysisTests(SimpleTestCase):
    def test_a_real_lift_is_found_with_the_right_size(self):
        plan = planned()
        res = ad_test.analyse(plan, figures(plan, effect=0.6))
        o = res["metrics"]["orders"]
        self.assertLess(o["p"], 0.01)
        self.assertGreater(o["low"], 0)
        self.assertTrue(o["low"] < 0.6 < o["high"])
        self.assertTrue(res["compliance"]["ok"])
        self.assertTrue(res["verdict"][0].startswith("Total orders went up"))

    def test_no_lift_is_not_called_a_lift(self):
        plan = planned()
        res = ad_test.analyse(plan, figures(plan, effect=0.0, seed=11))
        self.assertTrue(res["verdict"][0].startswith("No clear change"))

    def test_chance_alone_rarely_looks_real(self):
        hits = 0
        for seed in range(30):
            plan = planned(seed=seed + 100)
            o = ad_test.analyse(plan, figures(plan, effect=0.0, seed=seed))["metrics"]["orders"]
            hits += o["p"] < 0.05
        self.assertLessEqual(hits, 4)

    def test_a_budget_that_was_not_raised_stops_the_reading(self):
        plan = planned()
        res = ad_test.analyse(plan, figures(plan, effect=0.6, spend_rise=0.0))
        self.assertFalse(res["compliance"]["ok"])
        self.assertTrue(res["verdict"][0].startswith("The budget was not raised"))

    def test_the_cost_of_an_extra_order_and_the_break_even_verdict(self):
        plan = planned()
        data = figures(plan, effect=0.5, noise=0.1)
        cheap = ad_test.analyse(plan, data, margin=400)
        self.assertAlmostEqual(cheap["cost"]["point"], 200, delta=25)
        self.assertIn("paid for itself", " ".join(cheap["verdict"]))
        dear = ad_test.analyse(plan, data, margin=100)
        self.assertIn("lost money", " ".join(dear["verdict"]))
        unsure = ad_test.analyse(plan, data, margin=205)
        self.assertIn("cannot be called either way", " ".join(unsure["verdict"]))

    def test_no_extra_orders_leaves_the_cost_open_ended(self):
        plan = planned()
        res = ad_test.analyse(plan, figures(plan, effect=0.0, seed=5))
        self.assertFalse(res["cost"]["pinned"])

    def test_pairs_with_missing_days_are_dropped(self):
        plan = planned(n_pairs=10)
        data = figures(plan, effect=0.3)
        oid = plan["pairs"][0]["treated"]["id"]
        data["orders"][oid] = {d: v for d, v in data["orders"][oid].items() if d < START}
        res = ad_test.analyse(plan, data)
        self.assertEqual((res["pairs_used"], res["dropped"]), (9, 1))

    def test_sales_after_ads_is_worked_out(self):
        plan = planned()
        res = ad_test.analyse(plan, figures(plan, effect=0.6))
        # 0.6 extra orders x Rs400 minus Rs100 extra spend = Rs140 a day
        self.assertAlmostEqual(res["metrics"]["sales_after_ads"]["effect"], 140, delta=40)


class RelativeTests(SimpleTestCase):
    def test_a_share_lift_is_found_in_percent(self):
        plan = planned()
        res = ad_test.analyse(plan, figures(plan, effect=0.0, mult=0.3, noise=0.15))
        rel = res["metrics"]["orders"]["rel"]
        self.assertAlmostEqual(rel["pct"], 0.3, delta=0.06)
        self.assertTrue(rel["low"] < 0.3 < rel["high"])
        self.assertLess(rel["p"], 0.01)
        self.assertIn("Total orders went up about +30%", res["verdict"][0].replace("+29%", "+30%").replace("+31%", "+30%"))

    def test_one_giant_outlet_does_not_decide_the_percent(self):
        plan = planned()
        data = figures(plan, effect=0.0, mult=0.3, noise=0.15)
        big = plan["pairs"][0]
        for side, boost in (("treated", 10), ("control", 10)):
            oid = big[side]["id"]
            data["orders"][oid] = {d: v * boost for d, v in data["orders"][oid].items()}
        res = ad_test.analyse(plan, data)
        self.assertAlmostEqual(res["metrics"]["orders"]["rel"]["pct"], 0.3, delta=0.07)

    def test_pairs_with_a_zero_average_are_skipped_in_percent_not_dropped(self):
        rows = [{"tp": 0.0, "tq": 1.0, "cp": 1.0, "cq": 1.0}] + [{"tp": 2.0, "tq": 2.4, "cp": 2.0, "cq": 2.0}] * 5
        self.assertEqual(ad_test.summarise_relative(rows)["pairs"], 5)

    def test_too_few_pairs_gives_no_percent(self):
        self.assertIsNone(ad_test.summarise_relative([{"tp": 2.0, "tq": 2.4, "cp": 2.0, "cq": 2.0}] * 2))


class CommandTests(TestCase):
    def test_plan_then_report_end_to_end(self):
        from apps.masters.models import Industry, Kpi
        from apps.metrics.models import MetricDaily
        from apps.outlets.models import Brand, BrandOutlet, Client
        client = Client.objects.create(name="C")
        brand = Brand.objects.create(client=client, name="B", industry=Industry.objects.first())
        kpis = {k.code: k for k in Kpi.objects.filter(code__in=["delivered_orders", "ad_spend", "discount_given", "gross_revenue"])}
        rnd = random.Random(2)
        outlets = [BrandOutlet.objects.create(brand=brand, outlet_name=f"O{i}", area="A", city="Delhi", address="a") for i in range(16)]
        for o in outlets:
            size = rnd.uniform(2, 4)
            for k in range(1, 29):
                d = START - timedelta(days=k)
                for code, val in (("delivered_orders", size), ("ad_spend", 200.0), ("gross_revenue", size * 400), ("discount_given", size * 40)):
                    MetricDaily.objects.create(outlet=o, platform_id="zomato", kpi=kpis[code], metric_date=d, value=val)
        before = MetricDaily.objects.count()
        path = os.path.join(tempfile.mkdtemp(), "plan.json")
        out = StringIO()
        call_command("ad_test_plan", client=client.id, start=START.isoformat(), pairs=6, out=path, stdout=out)
        text = out.getvalue()
        self.assertIn("RAISE THE DAILY AD BUDGET AT THESE 6", text)
        self.assertIn("budget +50%", text)
        self.assertIn("(raise by Rs100)", text)
        self.assertIn("LEAVE THESE 6 OUTLETS EXACTLY AS THEY ARE", text)
        plan = ad_test.load_plan(path)
        self.assertEqual(len(plan["pairs"]), 6)
        self.assertEqual(MetricDaily.objects.count(), before)
        treated = {p["treated"]["id"] for p in plan["pairs"]}
        for o in outlets:
            for k in range(21):
                d = START + timedelta(days=k)
                t = o.id in treated
                for code, val in (("delivered_orders", 3.0 + (0.8 if t else 0)), ("ad_spend", 200.0 + (100 if t else 0)), ("gross_revenue", 1200.0), ("discount_given", 120.0)):
                    MetricDaily.objects.create(outlet=o, platform_id="zomato", kpi=kpis[code], metric_date=d, value=val)
        out = StringIO()
        call_command("ad_test_report", plan=path, margin=300.0, stdout=out)
        text = out.getvalue()
        self.assertIn("DID THE BUDGET RISE?", text)
        self.assertIn("Yes.", text)
        self.assertIn("total orders", text)
        self.assertIn("WHAT IT MEANS", text)
