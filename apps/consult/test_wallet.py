import math
from datetime import datetime, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet
from apps.payouts.models import PayoutCycle, PayoutOrder

from . import wallet as w


class Wallet(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.client_row = Client.objects.create(name="C", team="gurgaon")
        self.brand = Brand.objects.create(client=self.client_row, name="Biryani Co", industry=Industry.objects.first())
        self.o = [BrandOutlet.objects.create(brand=self.brand, outlet_name=f"Out {i}", area=f"Area {i}", zomato=ZomatoOutlet.objects.create(pk=str(900 + i))) for i in range(3)]
        self.kpi = {k.code: k for k in Kpi.objects.all()}

    def fill(self, outlet, first=40, last=1, platform="zomato", skip=(), **over):
        """Food worth ₹1,000 a day: ₹200 of discount, 10 orders, ₹50 of ads before GST."""
        sales = "gross_revenue" if platform == "zomato" else "net_revenue"
        rows = {sales: 800, "discount_given": 200, "delivered_orders": 10, "ad_spend": 50, **over}
        MetricDaily.objects.bulk_create([MetricDaily(outlet=outlet, platform_id=platform, kpi=self.kpi[k], metric_date=self.today - timedelta(days=i), value=v)
                                         for i in range(last, first + 1) for k, v in rows.items() if k not in skip])

    def pay(self, outlet, first=16, last=10, platform="zomato", status="PAID", fees=12, payout=64, n=10, breakdown=()):
        """`n` orders a day of ₹100 with ₹20 off, paid."""
        c = PayoutCycle.objects.create(outlet=outlet, platform_id=platform, start_date=self.today - timedelta(days=first), end_date=self.today - timedelta(days=last), status=status,
                                       fetched_at=timezone.now(), breakdown=list(breakdown))
        PayoutOrder.objects.bulk_create([PayoutOrder(cycle=c, order_id=f"{outlet.id}-{platform}-{i}-{j}", status="DELIVERED", subtotal=95, packaging_charge=5, restaurant_discount=20, fees_total=fees,
                                                     payout=payout, order_date=datetime.combine(self.today - timedelta(days=i), datetime.min.time(), w.IST) + timedelta(hours=1 + j)) for i in range(last, first + 1) for j in range(n)])
        return c

    def rows(self):
        return {(x["id"], x["platform"]): x for x in w.build()["outlets"]}

    def test_the_split_adds_up_and_ads_carry_gst(self):
        o = self.o[0]
        self.fill(o), self.pay(o)
        x = self.rows()[(o.id, "zomato")]
        self.assertEqual({k: x[k] for k in ("food", "discount", "ads", "fees", "other", "keeps")},
                         {"food": 28000, "discount": 5600, "ads": 1652, "fees": 3360, "other": 1120, "keeps": 16268})
        self.assertEqual((x["days"], x["exact"], x["missing"], x["team"]), (28, 7, [], "gurgaon"))

    def test_a_paid_day_uses_its_own_fees_and_a_day_that_does_not_match_the_rate(self):
        o = self.o[0]
        self.fill(o), self.pay(o), self.pay(o, first=9, last=9, fees=20, payout=56), self.pay(o, first=8, last=8, n=4)  # 4 of that day's 10 orders
        x = self.rows()[(o.id, "zomato")]
        self.assertEqual(x["exact"], 8)
        rate = (74 * 12 + 10 * 20) / (84 * 80)
        self.assertAlmostEqual(x["fees"], 70 * 12 + 200 + 20 * 800 * rate, delta=1)

    def test_what_is_missing_is_said_and_no_split_is_shown(self):
        a, b, c = self.o
        self.fill(a, skip=("ad_spend",)), self.pay(a)            # no ad figures: never taken as no ads
        self.fill(b), self.pay(b, status="TO BE PAID")
        self.fill(c, last=9), self.pay(c)                        # nothing for over a week
        got = self.rows()
        self.assertEqual([got[(o.id, "zomato")]["missing"] for o in (a, b, c)], [["ads"], ["paid"], ["sales"]])
        self.assertTrue(all("keeps" not in got[(o.id, "zomato")] for o in (a, b, c)))
        self.assertNotIn((a.id, "swiggy"), got)                  # not on Swiggy at all
        BrandOutlet.objects.create(brand=self.brand, outlet_name="Dine", zomato=ZomatoOutlet.objects.create(pk="990", is_dining=True))
        self.assertEqual(len(self.rows()), 3)                    # a dine-in listing sells no delivery
        self.assertEqual(set(w.NEED), {"sales", "ads", "paid"})

    def test_gaps_no_data_and_few_orders(self):
        a, b, c = self.o
        self.fill(a, first=18), self.pay(a)                      # 18 days only
        self.fill(c), self.pay(c, n=4)                           # 28 paid orders
        got = self.rows()
        self.assertEqual([got[(o.id, "zomato")]["missing"] for o in (a, b, c)], [["sales"], ["sales", "paid"], ["paid"]])

    def test_no_ads_is_a_real_zero(self):
        self.fill(self.o[0], ad_spend=0), self.pay(self.o[0])
        x = self.rows()[(self.o[0].id, "zomato")]
        self.assertEqual((x["missing"], x["ads"], x["keeps"]), ([], 0, 17920))

    def test_swiggy_and_money_that_belongs_to_no_order(self):
        o = self.o[0]
        self.fill(o, platform="swiggy")
        self.pay(o, platform="swiggy", breakdown=[{"id": "other_charges_refunds", "label": "Other", "items": [{"label": "Display Ads", "value": -900}, {"label": "Nil", "value": 0}]},
                                                  {"id": "total_fees", "label": "Fees", "items": [{"label": "Commission", "value": -500}]}])
        x = self.rows()[(o.id, "swiggy")]
        self.assertEqual((x["keeps"], x["apart"]), (16268, [{"label": "Display Ads", "amount": -900}]))

    def test_demo_client_and_access(self):
        self.fill(self.o[0]), self.pay(self.o[0])
        api = APIClient()
        self.assertIn(api.get("/api/staff/wallet-share").status_code, (401, 403))
        api.force_authenticate(get_user_model().objects.create_user("c", password="x"))
        self.assertEqual(api.get("/api/staff/wallet-share").status_code, 403)
        api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))
        self.assertEqual(len(api.get("/api/staff/wallet-share").json()["outlets"]), 3)
        self.client_row.is_demo = True
        self.client_row.save()
        self.assertEqual(w.build()["outlets"], [])

    def weeks(self, effect, n=16, ads=lambda i: 1000 + 700 * (i % 3), rate=lambda i: 0.2, noise=0.02):
        """`effect`: log change in orders per ₹1,000 of ads (with GST)."""
        out = {}
        for i in range(n):
            y = 5 + effect * ads(i) * w.GST / 1000 + noise * math.sin(7 * i) + 0.1 * math.cos(2 * i)  # the last part is the season
            out[i] = {"orders": math.exp(y), "ads": ads(i), "sales": 1000 * (1 - rate(i)), "disc": 1000 * rate(i)}
        return out, {("zomato", i): 0.1 * math.cos(2 * i) for i in range(n)}

    def test_past_weeks_speak_only_when_the_sign_is_clear(self):
        d = w.past(*self.weeks(0.12), "zomato")
        self.assertEqual((d["ads"]["says"], d["discount"]["says"]), ("clear", "same"))
        self.assertAlmostEqual(d["ads"]["effect"], 0.12, delta=0.03)
        self.assertEqual((d["ads"]["low"], d["ads"]["high"]), (1.18, 2.83))
        self.assertEqual(w.past(*self.weeks(0), "zomato")["ads"]["says"], "unclear")
        self.assertEqual(w.past(*self.weeks(-0.2), "zomato")["ads"]["says"], "unclear")
        self.assertEqual(w.past(*self.weeks(0.12, ads=lambda i: 1000), "zomato")["ads"]["says"], "same")
        self.assertEqual(w.past(*self.weeks(0.12, n=11), "zomato")["ads"]["says"], "few")
        self.assertNotIn("effect", w.past(*self.weeks(0), "zomato")["ads"])

    def test_weeks_need_every_day(self):
        o = self.o[0]
        with mock.patch.object(w, "PEERS", 1), mock.patch.object(w, "MIN_WEEKS", 2):
            self.fill(o, first=28)
            day = self.today - timedelta(days=1)
            full = w.weekly([o], day)[(o.id, "zomato")]
            self.assertIn(len(full), (3, 4))
            self.assertEqual({v["orders"] for v in full.values()}, {70})
            MetricDaily.objects.filter(kpi__code="ad_spend", metric_date=max(full).date() if hasattr(max(full), "date") else max(full)).delete()
            self.assertEqual(len(w.weekly([o], day)[(o.id, "zomato")]), len(full) - 1)
            self.assertEqual(len(w.season(w.weekly([o], day))), len(full) - 1)
