from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.insights.models import ItemSalesDaily
from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily, ReportRow
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.stockouts.models import StockOut

from . import action_points as ap
from .models import ActionMark


class ActionPoints(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.last = self.today - timedelta(days=1)
        self.client_row = Client.objects.create(name="C")
        self.brand = Brand.objects.create(client=self.client_row, name="Biryani Co", industry=Industry.objects.first())
        self.o = [BrandOutlet.objects.create(brand=self.brand, outlet_name=f"Out {i}", area=f"Area {i}") for i in range(5)]
        self.kpi = {k.code: k for k in Kpi.objects.all()}
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        self.url = f"/api/staff/brands/{self.brand.id}/action-points"

    def fill(self, outlet, first=45, last=1, platform="zomato", **over):
        """One value a day, `first` to `last` days ago."""
        base = {"impressions": 5000, "menu_views": 500, "delivered_orders": 50, "gross_revenue": 20000, "discount_given": 2500, "online_pct": 99}
        rows = {**base, **over}
        for i in range(last, first + 1):
            for k, v in rows.items():
                MetricDaily.objects.update_or_create(outlet=outlet, platform_id=platform, kpi=self.kpi[k], metric_date=self.today - timedelta(days=i), defaults={"value": v})

    def kinds(self, d):
        return [(x["outlet_id"], x["kind"]) for x in d["points"]]

    def test_a_drop_is_split_between_the_steps_and_the_reason_is_what_our_checks_found(self):
        o = self.o[0]
        self.fill(o)
        self.fill(o, first=7, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        for i in range(8, 20):
            ItemSalesDaily.objects.create(outlet=o, platform_id="zomato", day=self.today - timedelta(days=i), item_name="Mutton Biryani", quantity=20, orders=20)
        for i in (1, 2, 3):
            at = timezone.now() - timedelta(days=i)
            StockOut.objects.create(outlet=o, platform_id="zomato", item_name="Mutton Biryani", log_date=self.today - timedelta(days=i), first_detected_at=at,
                                    last_detected_at=at + timedelta(hours=3), downtime_minutes=180, is_active=False)
        d = ap.build(self.brand)
        self.assertEqual(self.kinds(d), [(o.id, "drop")])
        x, m = d["points"][0], d["sales"][0]
        self.assertEqual((x["rupees"], m["change"], m["steps"]), (56000, -56000, {"seen": 0, "open": 0, "order": -56000, "bill": 0}))
        self.assertIn("6%, usually 10%", x["what"])
        self.assertEqual(x["why"], ["Mutton Biryani, a best seller, was out of stock for an hour or more on 3 of the 7 days."])
        self.assertIn("Keep Mutton Biryani in stock", x["do"])

    def test_several_steps_add_up_to_the_change(self):
        self.fill(self.o[0])
        self.fill(self.o[0], first=7, impressions=4000, menu_views=440, delivered_orders=33, gross_revenue=15000, online_pct=80)
        d = ap.build(self.brand)
        self.assertAlmostEqual(sum(d["sales"][0]["steps"].values()), d["sales"][0]["change"], delta=3)
        self.assertGreater(d["sales"][0]["steps"]["open"], 0)  # 11% opened, 10% before: that step helped
        self.assertGreater(d["sales"][0]["steps"]["bill"], 0)

    def test_missing_days_late_figures_and_small_drops_say_nothing(self):
        a, b, c, e, _ = self.o
        self.fill(a)
        self.fill(a, first=7, gross_revenue=5000)
        MetricDaily.objects.filter(outlet=a, metric_date=self.today - timedelta(days=3), kpi=self.kpi["menu_views"]).delete()
        self.fill(b, last=8)  # nothing for a week
        self.fill(c)
        self.fill(c, first=7, gross_revenue=18000)  # 10% down
        self.fill(e, first=12)  # too new to know a usual week
        d = ap.build(self.brand)
        self.assertEqual(d["points"], [])
        self.assertEqual((d["outlets"], d["judged"]), (4, 1))

    def test_a_week_that_was_bad_everywhere_says_so_and_no_orders_at_all_is_told(self):
        for o in self.o:
            self.fill(o)
            self.fill(o, first=7, delivered_orders=35, gross_revenue=14000)
        self.fill(self.o[4], first=7, delivered_orders=0, gross_revenue=0)
        d = ap.build(self.brand)
        self.assertIn("5 of 5 outlets", d["points"][0]["note"])
        self.assertEqual((d["points"][0]["outlet_id"], d["points"][0]["rupees"]), (self.o[4].id, 140000))
        self.assertIn("no orders at all", d["points"][0]["what"])

    def report(self, outlet, metric, value, platform="zomato"):
        for i in range(1, 29):
            ReportRow.objects.create(outlet=outlet, platform_id=platform, section="S", metric=metric, value=value, metric_date=self.today - timedelta(days=i))

    def test_ads_whose_visitors_do_not_order(self):
        a, b = self.o[:2]
        self.fill(a, ad_spend=500, ad_sales=1200, ad_impressions=2000, ad_orders=3)
        self.fill(b, ad_spend=500, ad_sales=4000, ad_impressions=2000, ad_orders=10)
        self.report(a, "Ads click-through rate", 10)
        self.report(a, "New users", 20), self.report(a, "Repeat users", 70), self.report(a, "Lapsed users", 10)
        d = ap.build(self.brand)
        self.assertEqual(self.kinds(d), [(a.id, "ads")])
        view = {x["outlet_id"]: x for x in d["ads"]}
        self.assertEqual((view[a.id]["per_rupee"], view[a.id]["visitors"], view[a.id]["others"]), (2.4, 0.015, 47 / 300))
        self.assertEqual(view[a.id]["mix"], {"new": 0.2, "repeat": 0.7, "lapsed": 0.1})
        self.assertEqual((view[b.id]["verdict"], view[b.id]["visitors"]), ("good", None))  # no click rate: not compared, never guessed
        x = d["points"][0]
        self.assertEqual((x["rupees"], x["money"]), (3500, "spent on ads a week"))
        self.assertIn("1.5% of them, against 15.7% of everyone else", x["why"][0])
        self.assertIn("customers who have ordered before", x["do"])

    def test_swiggy_ads_use_its_own_visits_and_customer_counts(self):
        a = self.o[0]
        self.fill(a, platform="swiggy", net_revenue=20000, ad_spend=500, ad_sales=1000, ad_impressions=0, ad_orders=2)
        self.report(a, "CPC Menu Visits", 100, "swiggy")
        self.report(a, "New Customers", 30, "swiggy"), self.report(a, "Repeat Customers", 10, "swiggy")
        v = ap.build(self.brand)["ads"][0]
        self.assertEqual((v["visitors"], v["others"], v["mix"]), (0.02, 48 / 400, {"new": 0.75, "repeat": 0.25, "lapsed": 0.0}))

    def test_a_bigger_discount_is_judged_against_the_other_outlets(self):
        a, b, *rest = self.o
        for o in self.o:
            self.fill(o)
        self.fill(a, first=14, discount_given=4000)  # 80 an order, was 50, same sales
        self.fill(b, first=14, discount_given=5000, delivered_orders=60, gross_revenue=25000)
        d = ap.build(self.brand)
        verdict = {x["outlet_id"]: x["verdict"] for x in d["discounts"]}
        self.assertEqual((verdict[a.id], verdict[b.id], verdict[rest[0].id]), ("weak", "good", "same"))
        self.assertEqual(self.kinds(d), [(a.id, "discount")])
        self.assertEqual(d["points"][0]["rupees"], 10500)  # 30 more on 50 orders a day
        for o in rest:  # everyone else fell 30%: holding sales is then a good result
            self.fill(o, first=14, delivered_orders=35, gross_revenue=14000, discount_given=1750)
        self.assertEqual({x["outlet_id"]: x["verdict"] for x in ap.build(self.brand)["discounts"]}[a.id], "good")

    def test_done_hides_it_and_checks_it_two_weeks_later(self):
        o = self.o[0]
        self.fill(o)
        self.fill(o, first=7, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        body = {"outlet": o.id, "platform": "zomato", "kind": "drop", "status": "done"}
        d = self.api.post(self.url, body, format="json").json()
        self.assertEqual((d["points"], d["marks"][0]["result"]["state"], d["marks"][0]["by"]), ([], "waiting", "ops"))
        self.assertEqual(self.api.post(self.url, body, format="json").status_code, 404)  # already marked
        self.assertEqual(self.api.post(self.url, {**body, "status": "maybe"}, format="json").status_code, 400)
        m = ActionMark.objects.get()
        self.assertEqual(m.facts, {"sales": 84000, "usual": 140000})
        m.marked_on = self.today - timedelta(days=20)
        m.save()
        MetricDaily.objects.filter(outlet=o, kpi=self.kpi["gross_revenue"]).update(value=17000)  # 1,19,000 a week: past half way back
        self.assertEqual(ap.result(m, self.today)["state"], "better")
        MetricDaily.objects.filter(outlet=o, kpi=self.kpi["gross_revenue"]).update(value=13000)
        self.assertEqual(ap.result(m, self.today)["state"], "not_yet")
        MetricDaily.objects.filter(outlet=o, metric_date__gte=self.today - timedelta(days=10)).delete()
        self.assertEqual(ap.result(m, self.today)["state"], "waiting")
        d = self.api.delete(self.url, {"id": m.id}, format="json").json()
        self.assertEqual(d["marks"], [])

    def groups(self, outlet, first, last, new, repeat, lapsed):
        for i in range(last, first + 1):
            for metric, v in (("New users", new), ("Repeat users", repeat), ("Lapsed users", lapsed)):
                ReportRow.objects.update_or_create(outlet=outlet, platform_id="zomato", section="S", metric=metric, metric_date=self.today - timedelta(days=i), defaults={"value": v})

    def test_who_stopped_ordering(self):
        a, b, c, *_ = self.o
        for o in (a, b, c):
            self.fill(o)
            self.fill(o, first=7, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        self.groups(a, 35, 8, 40, 50, 10), self.groups(a, 7, 1, 10, 75, 15)  # new: 140 a week, now 21. Regulars 175, now 158
        self.groups(b, 35, 8, 40, 50, 10), self.groups(b, 7, 1, 40, 50, 10)  # everyone fell alike
        self.groups(c, 12, 1, 10, 75, 15)  # too few earlier days to compare
        got = {x["outlet_id"]: x for x in ap.build(self.brand)["points"]}
        self.assertEqual([got[o.id]["cause"] for o in (a, b, c)], ["new", "none", "none"])
        self.assertIn("about 21 this week, usually 140. Customers who had ordered before: 158, usually 175.", got[a.id]["why"][0])
        self.assertEqual((got[a.id]["label"], got[a.id]["change_pct"]), ("Losing new customers", -40.0))

    def test_which_views_were_lost(self):
        a, b, c, *_ = self.o
        for o in (a, b, c):
            self.fill(o, ad_impressions=2000, ad_spend=400)
        low = {"menu_views": 300, "delivered_orders": 30, "gross_revenue": 12000, "discount_given": 1500, "impressions": 3000}
        self.fill(a, first=7, ad_impressions=100, ad_spend=390, **low)
        self.fill(b, first=7, ad_impressions=2000, ad_spend=400, **low)
        self.fill(c, first=7, ad_impressions=100, ad_spend=50, **low)
        got = {x["outlet_id"]: x for x in ap.build(self.brand)["points"] if x["kind"] == "drop"}
        self.assertEqual([got[o.id]["cause"] for o in (a, b, c)], ["ad_views", "reach", "ads_cut"])  # the spend was cut: said first
        self.assertIn("700 a week, usually 14,000. Ad spend was ₹390 a day, usually ₹400.", got[a.id]["why"][0])
        self.assertIn("7,000 a week, usually 21,000", got[b.id]["why"][0])

    def test_lost_before_or_after_the_cart(self):
        a, b, *_ = self.o
        for o in (a, b):
            self.fill(o, add_to_cart=100)
        self.fill(a, first=7, add_to_cart=60, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        self.fill(b, first=7, add_to_cart=100, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        got = {x["outlet_id"]: x for x in ap.build(self.brand)["points"]}
        self.assertIn("fewer add a dish: 12%, usually 20%", got[a.id]["what"])
        self.assertIn("leave at the cart: 30% order, usually 50%", got[b.id]["what"])
        self.assertIn("delivery fee", got[b.id]["do"])

    def test_every_client_at_once_says_the_same_and_what_is_urgent(self):
        a, b, c, *_ = self.o
        for o in (a, b, c):
            self.fill(o)
        self.fill(a, first=7, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        self.fill(b, first=7, delivered_orders=47, gross_revenue=18000)  # 10% down: nothing
        other = Client.objects.create(name="D")
        small = BrandOutlet.objects.create(brand=Brand.objects.create(client=other, name="Tea Co", industry=Industry.objects.first()), outlet_name="T", area="Area 0")
        self.fill(small, gross_revenue=5000, delivered_orders=20, discount_given=500)
        self.fill(small, first=7, gross_revenue=4000, delivered_orders=16, discount_given=400)  # ₹7,000 and 20% down
        demo = Client.objects.create(name="Demo", is_demo=True)
        hidden = BrandOutlet.objects.create(brand=Brand.objects.create(client=demo, name="Demo", industry=Industry.objects.first()), outlet_name="X", area="X")
        self.fill(hidden), self.fill(hidden, first=7, gross_revenue=2000)
        got = {x["id"]: x for x in self.api.get("/api/staff/action-points").json()["outlets"]}
        self.assertNotIn(hidden.id, got)
        self.assertEqual([[y["level"] for y in got[o.id]["points"]] for o in (a, b, small)], [["urgent"], [], ["watch"]])
        self.assertEqual((got[b.id]["judged"], got[self.o[4].id]["judged"]), (["zomato"], []))
        self.assertEqual(got[a.id]["points"], self.api.get(self.url).json()["points"])
        c = APIClient()
        c.force_authenticate(get_user_model().objects.create_user("cl2", password="x"))
        self.assertEqual(c.get("/api/staff/action-points").status_code, 403)

    def test_only_the_team_and_never_the_sample_client(self):
        c = APIClient()
        c.force_authenticate(get_user_model().objects.create_user("cl", password="x"))
        self.assertEqual(c.get(self.url).status_code, 403)
        self.fill(self.o[0])
        self.fill(self.o[0], first=7, delivered_orders=30, gross_revenue=12000, discount_given=1500)
        self.assertEqual(len(self.api.get(self.url).json()["points"]), 1)
        Client.objects.filter(id=self.client_row.id).update(is_demo=True)
        self.assertEqual(self.api.get(self.url).json()["points"], [])
