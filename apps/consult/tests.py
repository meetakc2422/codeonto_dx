from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.alerts.notify import IST
from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.insights.models import ItemSalesDaily
from apps.stockouts.models import StockOut
from apps.uptime.models import OfflineEpisode, UptimeDaily

from . import funnel, plans, rules, service
from .models import Advice, Consultation, ConsultPlan, ConsultSetting

DAY = date(2026, 11, 16)  # a Monday


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_row = Client.objects.create(name="C", contact_phone="9999999999", contact_email="owner@example.com")
        ind = Industry.objects.first()
        cls.brand = Brand.objects.create(client=cls.client_row, name="Biryani Co", industry=ind)
        cls.o1 = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Noida 104", area="Sector 104", city="Noida", address="Plot 1, Sector 104")
        cls.o2 = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Noida 50", area="Sector 50", city="Noida", address="Plot 9, Sector 50")
        cls.kpi = {k.code: k for k in Kpi.objects.filter(code__in=rules.KPIS + ["menu_images_pct"])}

    def put(self, outlet, code, day, value, platform="zomato", weight=1):
        MetricDaily.objects.update_or_create(outlet=outlet, platform_id=platform, kpi=self.kpi[code], metric_date=day,
                                             defaults={"value": value, "weight": weight})

    def steady(self, outlet, days=45, orders=50, sales=25000, platform="zomato"):
        """An ordinary run of days before DAY: the baseline."""
        for i in range(1, days + 1):
            d = DAY - timedelta(days=i)
            self.put(outlet, "delivered_orders", d, orders, platform)
            self.put(outlet, rules.SALES_KPI[platform], d, sales, platform)
            self.put(outlet, "avg_order_value", d, sales / orders, platform)
            self.put(outlet, "impressions", d, 5000, platform)
            self.put(outlet, "menu_views", d, 600, platform)
            self.put(outlet, "menu_to_order_pct", d, 8.3, platform)
            self.put(outlet, "discount_given", d, sales * 0.1, platform)

    def today(self, outlet, orders=50, sales=25000, imp=5000, mv=600, conv=8.3, platform="zomato"):
        self.put(outlet, "delivered_orders", DAY, orders, platform)
        self.put(outlet, rules.SALES_KPI[platform], DAY, sales, platform)
        self.put(outlet, "avg_order_value", DAY, sales / max(orders, 1), platform)
        self.put(outlet, "impressions", DAY, imp, platform)
        self.put(outlet, "menu_views", DAY, mv, platform)
        self.put(outlet, "menu_to_order_pct", DAY, conv, platform)
        self.put(outlet, "discount_given", DAY, sales * 0.1, platform)


    def photos(self, outlet, pct=60, day=DAY):
        """Missing menu photos: the kind of finding the owner is told (an outage is not)."""
        self.put(outlet, "menu_images_pct", day, pct)
        self.put(self.o2 if outlet == self.o1 else self.o1, "menu_images_pct", day, 100)

    def outage(self, outlet, day=DAY, minutes=100, hour=13):
        start = datetime(day.year, day.month, day.day, hour, 0, tzinfo=IST)
        OfflineEpisode.objects.create(outlet=outlet, platform_id="zomato", is_active=False, log_date=day, first_detected_at=start,
                                      last_detected_at=start + timedelta(minutes=minutes), restored_at=start + timedelta(minutes=minutes), downtime_minutes=minutes)


class RuleTests(Base):
    def found(self):
        return rules.findings([self.o1, self.o2], DAY)[0]

    def test_quiet_when_normal(self):
        self.steady(self.o1)
        self.today(self.o1)
        self.assertEqual(self.found(), [])

    def test_orders_fell_names_the_stage_and_counts(self):
        self.steady(self.o1)
        self.today(self.o1, orders=36, sales=18000, conv=6.0)
        f = [x for x in self.found() if x.rule == "F1"][0]
        self.assertIn("36 orders yesterday, usually 50.", f.problem)
        self.assertIn("Out of 100 people who opened your menu, 6 ordered. Usually 8.", f.problem)
        self.assertEqual(round(f.rupees), (50 - 36) * 500)

    def test_small_outlets_are_not_flagged_for_noise(self):
        self.steady(self.o1, orders=6, sales=3000)
        self.today(self.o1, orders=2, sales=1000)
        self.assertFalse([x for x in self.found() if x.rule == "F1"])

    def test_discount_share(self):
        self.steady(self.o1)
        for i in range(7):
            self.put(self.o1, "discount_given", DAY - timedelta(days=i), 25000 * 0.3)
        self.today(self.o1)
        self.put(self.o1, "discount_given", DAY, 25000 * 0.3)
        f = [x for x in self.found() if x.rule == "D2"][0]
        self.assertIn("₹23 of every ₹100", f.problem)  # sales are after discount: 7,500 off orders worth 32,500
        self.assertIn("before discount, ₹650", f.action)

    def test_bigger_discount_is_not_a_smaller_bill(self):
        self.steady(self.o1)
        self.today(self.o1)
        for i in range(7):  # the same orders, more of each taken off as discount
            self.put(self.o1, rules.SALES_KPI["zomato"], DAY - timedelta(days=i), 20000)
            self.put(self.o1, "discount_given", DAY - timedelta(days=i), 7500)
        self.assertFalse([x for x in self.found() if x.rule == "F6"])

    def test_days_without_a_discount_figure_are_left_out_of_the_share(self):
        self.steady(self.o1)
        self.today(self.o1)
        for i in range(2, 7):
            self.put(self.o1, "discount_given", DAY - timedelta(days=i), 25000 * 0.3)
        MetricDaily.objects.filter(outlet=self.o1, kpi=self.kpi["discount_given"], metric_date__gt=DAY - timedelta(days=2)).delete()
        f = [x for x in self.found() if x.rule == "D2"][0]
        self.assertIn("₹23 of every ₹100", f.problem)

    def test_offline_shared_kitchen_is_one_finding(self):
        other = Brand.objects.create(client=self.client_row, name="Rolls Co", industry=self.brand.industry)
        twin = BrandOutlet.objects.create(brand=other, outlet_name="Rolls 104", area="Sector 104", address="Plot 1, Sector 104")
        for o in (self.o1, twin):
            self.steady(o)
            self.today(o)
            start = datetime(2026, 11, 16, 13, 0, tzinfo=IST)
            OfflineEpisode.objects.create(outlet=o, platform_id="zomato", is_active=False, log_date=DAY, first_detected_at=start,
                                          last_detected_at=start + timedelta(minutes=100), restored_at=start + timedelta(minutes=100), downtime_minutes=100)
        found = rules.findings([self.o1, self.o2, twin], DAY)[0]
        off = [x for x in found if x.rule in ("O1", "O7")]
        self.assertEqual(len(off), 1)
        self.assertEqual(off[0].rule, "O7")
        self.assertIn("1 hour 40 minutes", off[0].problem)
        self.assertIn("Biryani Co, Rolls Co", off[0].problem)

    def test_labels(self):
        data = rules.Data([self.o1, self.o2], DAY)
        self.assertEqual(rules.label(self.o1, data), "Sector 104")
        other = Brand.objects.create(client=self.client_row, name="Rolls Co", industry=self.brand.industry)
        twin = BrandOutlet.objects.create(brand=other, outlet_name="Rolls 104", area="Sector 104")
        data = rules.Data([self.o1, twin], DAY)
        self.assertEqual(rules.label(twin, data), "Rolls Co, Rolls 104, Sector 104")

    def test_money_format(self):
        self.assertEqual(rules.rs(640), "₹640")
        self.assertEqual(rules.rs(6412), "₹6,400")
        self.assertEqual(rules.rs(184000), "₹1.84 L")
        self.assertEqual(rules.minutes(100), "1 hour 40 minutes")


class BuildTests(Base):
    def test_no_figures_builds_nothing(self):
        self.steady(self.o1)
        self.assertIsNone(service.build(self.client_row, DAY))
        self.assertFalse(Consultation.objects.exists())

    def test_builds_message_and_a_plan_for_missing_photos(self):
        self.steady(self.o1)
        self.today(self.o1)
        self.photos(self.o1)
        c = service.build(self.client_row, DAY)
        self.assertEqual(c.status, "preview")
        c.status = "sent"
        c.save()
        self.assertIn("Yesterday (Mon 16 Nov): sales ₹25,000. A usual Monday: ₹25,000.", c.text)
        self.assertEqual(c.whatsapp_params, [c.header, "🔴 Menu photos missing at Sector 104 (Zomato)"])
        self.assertEqual(service.template(c), "daily_account_report_1")
        self.assertIn("Sector 104: only 60 of every 100 menu items have a photo.", c.email_text)
        self.assertIn(f"/c/{c.token}", c.email_text)
        self.assertEqual(c.header_hi, "कल (16 Nov) की बिक्री: ₹25,000। आम सोमवार को: ₹25,000।")
    def test_an_outage_is_not_in_the_owners_message_at_all(self):
        for o, minutes in ((self.o1, 60), (self.o2, 200)):
            self.steady(o)
            self.today(o)
            self.outage(o, minutes=minutes)
        c = service.build(self.client_row, DAY)
        self.assertEqual(c.whatsapp_params, [c.header])
        self.assertEqual(len([f for f in c.findings if f["rule"] == "O1"]), 2)  # staff still see them
        self.assertFalse(any(f.get("top") for f in c.findings))
    def test_outlets_are_counted_not_dishes(self):
        for o in (self.o1, self.o2):
            self.steady(o)
            self.today(o)
            for dish in ("Paneer Roll", "Egg Roll"):
                for i in range(1, 8):
                    ItemSalesDaily.objects.create(outlet=o, platform_id="zomato", item_name=dish, day=DAY - timedelta(days=i), quantity=5)
                at = datetime(2026, 11, 16, 19, 0, tzinfo=IST)
                StockOut.objects.create(outlet=o, platform_id="zomato", item_name=dish, is_active=False, log_date=DAY, first_detected_at=at,
                                        last_detected_at=at, restored_at=at + timedelta(hours=2), downtime_minutes=120)
        c = service.build(self.client_row, DAY)
        self.assertTrue(c.whatsapp_params[1].endswith("and 1 more outlet"), c.whatsapp_params[1])

    def test_overnight_outage_is_kept_for_staff_not_told_to_the_owner(self):
        self.steady(self.o1)
        self.today(self.o1)
        self.outage(self.o1, hour=23, minutes=330)
        c = service.build(self.client_row, DAY)
        self.assertEqual([f["rule"] for f in c.findings if f["rule"] == "O1"], ["O1"])
        self.assertEqual(c.whatsapp_params, [c.header])
    def test_a_dish_out_all_day_says_restock(self):
        self.steady(self.o1)
        self.today(self.o1)
        for i in range(1, 8):
            ItemSalesDaily.objects.create(outlet=self.o1, platform_id="zomato", item_name="Paneer Roll", day=DAY - timedelta(days=i), quantity=5)
        at = datetime(2026, 11, 16, 6, 0, tzinfo=IST)
        StockOut.objects.create(outlet=self.o1, platform_id="zomato", item_name="Paneer Roll", is_active=False, log_date=DAY, first_detected_at=at,
                                last_detected_at=at, restored_at=at + timedelta(hours=14), downtime_minutes=840, mealtime="Breakfast")
        f = [x for x in rules.findings([self.o1], DAY)[0] if x.rule == "O2"][0]
        self.assertIn("was out of stock for 14 hours (most of the day).", f.problem)
        self.assertEqual(f.action, "restock Paneer Roll today, or switch it off on the app until it is back.")

    def test_owner_is_told_hard_facts_only(self):
        self.steady(self.o1)
        self.today(self.o1, orders=36, sales=18000, conv=6.0)
        c = service.build(self.client_row, DAY)
        self.assertIn("F1", [f["rule"] for f in c.findings])  # staff still see it
        self.assertEqual(c.whatsapp_params, [c.header])
        self.assertNotIn("36 orders", c.email_text)
        self.assertNotIn("EVERYTHING ELSE", c.email_text)

    def test_sent_consultation_is_not_rebuilt(self):
        self.steady(self.o1)
        self.today(self.o1)
        c = service.build(self.client_row, DAY)
        c.status = "sent"
        c.save()
        self.assertIsNone(service.build(self.client_row, DAY))

    @patch.object(service, "_whatsapp", return_value=None)
    def test_send_uses_template_and_email(self, wa):
        self.steady(self.o1)
        self.today(self.o1)
        self.outage(self.o1)
        c = service.build(self.client_row, DAY)
        self.assertIsNone(service.send(c))
        wa.assert_called_once()
        self.assertEqual(wa.call_args[0][0], "9999999999")
        self.assertEqual(wa.call_args[0][2], c.whatsapp_params)
        self.assertEqual(wa.call_args[1]["url_suffix"], c.token)
        c.refresh_from_db()
        self.assertEqual(c.status, "sent")
        from django.core import mail
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])

    @patch.object(service, "_whatsapp", return_value=None)
    def test_run_sends_on_its_own_once(self, wa):
        ConsultSetting.objects.create(client=self.client_row, is_active=True)
        self.steady(self.o1)
        self.today(self.o1, orders=36, sales=18000, conv=6.0)
        now = datetime(2026, 11, 17, 12, 0, tzinfo=IST)
        with patch.object(service, "missing_data", return_value=""):
            self.assertIn("C: sent", service.run(now=now))
            self.assertEqual(service.run(now=now), [])
        wa.assert_called_once()
        self.assertEqual(Consultation.objects.get().status, "sent")

    def test_run_waits_for_figures_then_sends_what_it_has(self):
        ConsultSetting.objects.create(client=self.client_row, is_active=True)
        self.steady(self.o1)
        self.today(self.o1)
        with patch.object(service, "missing_data", return_value="Swiggy 1 of 1 outlets"), patch.object(service, "_whatsapp", return_value=None) as wa:
            self.assertIn("C: waiting (Swiggy 1 of 1 outlets)", service.run(now=datetime(2026, 11, 17, 9, 0, tzinfo=IST)))
            wa.assert_not_called()
            self.assertIn("C: sent", service.run(now=datetime(2026, 11, 17, 11, 30, tzinfo=IST)))
        self.assertIn("Some figures were not in yet: Swiggy 1 of 1 outlets.", Consultation.objects.get().email_text)

    def test_failed_send_is_retried_then_given_up(self):
        ConsultSetting.objects.create(client=self.client_row, is_active=True, email="")
        self.client_row.contact_email = ""
        self.client_row.save()
        self.steady(self.o1)
        self.today(self.o1)
        now = datetime(2026, 11, 17, 12, 0, tzinfo=IST)
        with patch.object(service, "missing_data", return_value=""), patch.object(service, "_whatsapp", return_value="HTTP 400") as wa:
            for _ in range(5):
                service.run(now=now)
        self.assertEqual(wa.call_count, service.MAX_TRIES)
        c = Consultation.objects.get()
        self.assertEqual((c.status, c.tries), ("failed", service.MAX_TRIES))


class FollowupTests(Base):
    def test_orders_recovered(self):
        self.steady(self.o1)
        self.today(self.o1, orders=36, sales=18000, conv=6.0)
        c = Consultation.objects.create(client=self.client_row, day=DAY, token="t" * 24, status="sent")
        f = [x for x in rules.findings([self.o1], DAY)[0] if x.rule == "F1"][0]
        a = Advice.objects.create(consultation=c, outlet=self.o1, platform="zomato", rule="F1", key=f.key, given_on=DAY, problem=f.problem,
                                  action=f.action, followup=f.followup, due=DAY + timedelta(days=7))
        self.put(self.o1, "delivered_orders", DAY + timedelta(days=7), 48)
        self.assertEqual(service.followups(a.due + timedelta(days=1)), 1)
        a.refresh_from_db()
        self.assertEqual(a.result, "worked")
        self.assertIn("Then 50 orders, the same day a week later 48 orders.", a.result_text)


class PlanTests(Base):
    """One outlet whose ads earn little, one whose ads earn well."""

    def ads(self, outlet, first, last, spend, sales, orders):
        for i in range((last - first).days + 1):
            d = first + timedelta(days=i)
            self.put(outlet, "ad_spend", d, spend)
            self.put(outlet, "ad_sales", d, sales)
            self.put(outlet, "delivered_orders", d, orders)

    def history(self, o1_sales=600):
        start = DAY - timedelta(days=45)
        self.ads(self.o1, start, DAY, 500, o1_sales, 5)
        self.ads(self.o2, start, DAY, 300, 3000, 4)

    def build(self, day=DAY):
        return service.build(self.client_row, day)

    def test_suggests_halving_where_ads_earn_little_and_compares(self):
        self.history()
        c = self.build()
        plan = ConsultPlan.objects.get()
        self.assertEqual([x["id"] for x in plan.outlets], [self.o1.id])
        self.assertEqual([x["id"] for x in plan.compare], [self.o2.id])
        self.assertIn("from about ₹500 to ₹250", " ".join(c.plan["lines"]))
        self.assertIn("SUGGESTED PLAN", c.email_text)
        self.assertFalse([f for f in c.findings if f["rule"] in ("A1", "A3")])  # no ad advice that contradicts the plan
        self.build()
        self.assertEqual(ConsultPlan.objects.count(), 1)

    def test_no_plan_when_ads_earn_well(self):
        self.history(o1_sales=5000)
        self.assertEqual(self.build().plan, {})
        self.assertFalse(ConsultPlan.objects.exists())

    def running(self, orders_after):
        self.history()
        self.build()
        plan = ConsultPlan.objects.get()
        plan.status, plan.started_on = "running", DAY + timedelta(days=1)
        plan.save()
        end = plan.started_on + timedelta(days=13)
        self.ads(self.o1, plan.started_on, end, 250, 400, orders_after)
        self.ads(self.o2, plan.started_on, end, 300, 3000, 4)
        return plan

    def test_running_plan_reports_progress_then_keep(self):
        plan = self.running(orders_after=5)
        section = plans.section(plan, plan.started_on + timedelta(days=8))  # ad figures are 2 days behind: 8 are in
        self.assertIn("Day 9 of 14", section["lines"][0])
        self.assertIn("First 8 days: ad spend ₹2,000 (it was ₹4,000), 40 orders (it was 40).", section["lines"][1])
        self.assertEqual(plans.finish(plan.started_on + timedelta(days=16)), 1)
        plan.refresh_from_db()
        self.assertEqual((plan.status, plan.result), ("done", "worked"))

    def test_orders_falling_says_put_the_budget_back(self):
        plan = self.running(orders_after=2)
        self.assertIn("put the budget back now", " ".join(plans.section(plan, plan.started_on + timedelta(days=9))["lines"]))
        plans.finish(plan.started_on + timedelta(days=16))
        plan.refresh_from_db()
        self.assertEqual(plan.result, "not_yet")

    def offline(self, outlet, day, hour=13, minutes=60):
        start = datetime(day.year, day.month, day.day, hour, 0, tzinfo=IST)
        OfflineEpisode.objects.create(outlet=outlet, platform_id="zomato", is_active=False, log_date=day, first_detected_at=start,
                                      last_detected_at=start + timedelta(minutes=minutes), restored_at=start + timedelta(minutes=minutes), downtime_minutes=minutes)

    def test_offline_comes_before_ads(self):
        self.history()
        for i in (0, 2):
            self.offline(self.o2, DAY - timedelta(days=i))
        self.build()
        plan = ConsultPlan.objects.get()
        self.assertEqual((plan.kind, [x["id"] for x in plan.outlets]), ("open", [self.o2.id]))

    def test_plan_leads_the_message_without_repeating_itself(self):
        self.history()
        for i in (0, 2):
            self.offline(self.o2, DAY - timedelta(days=i))
        self.offline(self.o1, DAY)
        c = self.build()
        self.assertEqual(c.whatsapp_params[1:], ["🔴 Offline at mealtimes at Sector 50 (Zomato)"])  # the lone outage at Sector 104 is not told
        self.assertNotIn("ALSO TODAY", c.email_text)
        self.assertEqual([f["outlet_id"] for f in c.findings if f["rule"] == "O1"], [self.o1.id])

    def test_missing_photos_are_a_finding(self):
        self.put(self.o1, "menu_images_pct", DAY, 60)
        self.put(self.o2, "menu_images_pct", DAY, 100)
        found = [f for f in rules.findings([self.o1, self.o2], DAY)[0] if f.rule == "P1"]
        self.assertEqual([(f.outlet, f.problem) for f in found], [(self.o1, "Only 60 of every 100 menu items have a photo.")])

    def test_offline_outside_mealtimes_is_not_a_plan(self):
        self.history(o1_sales=5000)
        for i in (0, 2):
            self.offline(self.o2, DAY - timedelta(days=i), hour=16, minutes=120)
        self.assertEqual(self.build().plan, {})

    def test_offline_result_needs_our_checks(self):
        self.history()
        for i in (0, 2):
            self.offline(self.o2, DAY - timedelta(days=i))
        self.build()
        plan = ConsultPlan.objects.get()
        plan.status, plan.started_on = "running", DAY + timedelta(days=1)
        plan.save()
        self.assertEqual(plans.BY_CODE["open"].verdict(plan)[0], "unclear")
        for i in range(14):
            UptimeDaily.objects.create(outlet=self.o2, platform_id="zomato", day=plan.started_on + timedelta(days=i), checks=100, online_checks=100)
        self.assertEqual(plans.BY_CODE["open"].verdict(plan)[0], "worked")

    def test_top_dish_running_out(self):
        self.history()
        for i in range(1, 15):
            ItemSalesDaily.objects.create(outlet=self.o1, platform_id="zomato", item_name="Paneer Roll", day=DAY - timedelta(days=i), quantity=5)
        for i in range(3):
            d = DAY - timedelta(days=i)
            at = datetime(d.year, d.month, d.day, 19, 0, tzinfo=IST)
            StockOut.objects.create(outlet=self.o1, platform_id="zomato", item_name="Paneer Roll", is_active=False, log_date=d,
                                    first_detected_at=at, last_detected_at=at, restored_at=at + timedelta(hours=2), downtime_minutes=120)
        c = self.build()
        self.assertEqual(ConsultPlan.objects.get().kind, "stock")
        self.assertIn("Paneer Roll was out of stock for an hour or more on 3 of the last 7 days", " ".join(c.plan["lines"]))

    def test_missing_photos(self):
        self.history()
        self.put(self.o1, "menu_images_pct", DAY, 60)
        self.put(self.o2, "menu_images_pct", DAY, 100)
        c = self.build()
        self.assertEqual(ConsultPlan.objects.get().kind, "photos")
        self.assertIn("only 60 of every 100 menu items have a photo", " ".join(c.plan["lines"]))

    def test_dismissed_kind_gives_way_to_the_next(self):
        self.history()
        self.put(self.o1, "menu_images_pct", DAY, 60)
        self.put(self.o2, "menu_images_pct", DAY, 100)
        self.build()
        ConsultPlan.objects.update(status="dismissed", finished_on=DAY)
        self.build()
        self.assertEqual(ConsultPlan.objects.exclude(status="dismissed").get().kind, "ads")

    def test_staff_start_it(self):
        self.history()
        self.build()
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))
        plan = ConsultPlan.objects.get()
        r = api.post("/api/staff/consultations/plan", {"plan": plan.id, "action": "start", "date": "2026-11-18"}, format="json")
        self.assertEqual(r.status_code, 200)
        plan.refresh_from_db()
        self.assertEqual((plan.status, plan.started_on.isoformat()), ("running", "2026-11-18"))
        self.assertEqual(api.post("/api/staff/consultations/plan", {"plan": plan.id, "action": "start"}, format="json").status_code, 400)


class ApiTests(Base):
    def setUp(self):
        self.api = APIClient()
        self.staff = get_user_model().objects.create_user("staff", password="x", is_staff=True)
        self.owner = get_user_model().objects.create_user("owner", password="x")

    def test_staff_only(self):
        self.api.force_authenticate(self.owner)
        self.assertEqual(self.api.get("/api/staff/consultations").status_code, 403)
        self.assertEqual(self.api.get("/api/staff/consultations/settings").status_code, 403)

    def test_the_list_can_be_limited_to_one_client(self):
        from apps.outlets.models import Client
        other = Client.objects.create(name="Other")
        self.api.force_authenticate(self.staff)
        self.api.put("/api/staff/consultations/settings", {"client": self.client_row.id, "is_active": True, "whatsapp": "9888888888"}, format="json")
        self.steady(self.o1)
        self.today(self.o1)
        self.photos(self.o1)
        self.api.post("/api/staff/consultations/build", {"day": DAY.isoformat()}, format="json")
        both = self.api.get("/api/staff/consultations", {"day": DAY.isoformat()}).data
        self.assertEqual(len(both["consultations"]), 1)
        self.assertIsNone(both["switched_on"])
        mine = self.api.get("/api/staff/consultations", {"day": DAY.isoformat(), "client": self.client_row.id}).data
        self.assertEqual((len(mine["consultations"]), mine["switched_on"]), (1, True))
        theirs = self.api.get("/api/staff/consultations", {"day": DAY.isoformat(), "client": other.id}).data
        self.assertEqual((theirs["consultations"], theirs["switched_on"]), ([], False))

    @patch.object(service, "_whatsapp", return_value=None)
    def test_preview_sends_nothing_then_the_run_sends_it(self, wa):
        self.api.force_authenticate(self.staff)
        r = self.api.put("/api/staff/consultations/settings", {"client": self.client_row.id, "is_active": True, "whatsapp": "9888888888"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.steady(self.o1)
        self.today(self.o1)
        self.photos(self.o1)
        r = self.api.post("/api/staff/consultations/build", {"day": DAY.isoformat()}, format="json")
        self.assertIn("C: ", r.data["said"][0])
        c = self.api.get("/api/staff/consultations", {"day": DAY.isoformat()}).data["consultations"][0]
        self.assertEqual(c["status"], "preview")
        wa.assert_not_called()
        with patch.object(service, "missing_data", return_value=""):
            service.run(now=datetime(2026, 11, 17, 12, 0, tzinfo=IST))
        self.assertEqual(wa.call_args[0][0], "9888888888")
        self.assertEqual(Consultation.objects.get().status, "sent")
        self.assertEqual(wa.call_count, 1)


class OwnerPageTests(Base):
    def setUp(self):
        from django.test import Client as Browser
        self.web = Browser()
        self.steady(self.o1)
        self.today(self.o1)
        self.photos(self.o1)
        self.c = service.build(self.client_row, DAY)

    def sent(self, days_ago=0):
        from django.utils import timezone
        self.c.status, self.c.sent_at = "sent", timezone.now() - timedelta(days=days_ago)
        self.c.save()

    def test_preview_is_staff_only(self):
        self.assertEqual(self.web.get(f"/c/{self.c.token}").status_code, 404)
        staff = get_user_model().objects.create_user("staff", password="x", is_staff=True)
        self.web.force_login(staff)
        r = self.web.get(f"/c/{self.c.token}")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Preview:")

    def test_sent_page_shows_findings_and_no_login_needed(self):
        self.sent()
        r = self.web.get(f"/c/{self.c.token}")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Greetings from Codeonto.")
        self.assertContains(r, "add the missing menu photos")
        self.assertContains(r, "हिंदी में सुनें")
        self.assertEqual(r["X-Robots-Tag"], "noindex, nofollow")
        self.assertEqual(self.web.get("/c/not-a-real-token").status_code, 404)

    def test_the_page_can_be_saved_as_a_pdf_while_it_is_live(self):
        self.sent()
        r = self.web.get(f"/c/{self.c.token}/pdf")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertContains(self.web.get(f"/c/{self.c.token}"), f"/c/{self.c.token}/pdf")
        from apps.consult.pdf import build_consult_pdf
        self.assertIn(self.c.token.encode(), build_consult_pdf(self.c))  # the link back to the page, where the voice note plays
        self.assertEqual(self.web.get("/c/not-a-real-token/pdf").status_code, 404)
        self.sent(days_ago=8)
        self.assertEqual(self.web.get(f"/c/{self.c.token}/pdf").status_code, 410)

    def test_expires_after_7_days(self):
        self.sent(days_ago=8)
        r = self.web.get(f"/c/{self.c.token}")
        self.assertEqual(r.status_code, 410)
        self.assertNotContains(r, "was off for", status_code=410)
        self.assertEqual(self.web.get(f"/c/{self.c.token}/audio/en").status_code, 410)

    def test_voice_note_made_once_then_reused(self):
        import tempfile
        from django.test import override_settings
        from . import page
        self.sent()
        with override_settings(CONSULT_AUDIO_DIR=tempfile.mkdtemp()), patch.object(page, "speak", return_value=(b"\x00\x00" * 2400, 24000)) as speak:
            r = self.web.get(f"/c/{self.c.token}/audio/hi")
            self.assertEqual((r.status_code, r["Content-Type"]), (200, "audio/wav"))
            self.web.get(f"/c/{self.c.token}/audio/hi")
            speak.assert_called_once()
            said = speak.call_args[0][0]
            self.assertIn("25,000 रुपये", said)
            self.assertNotIn("₹", said)

    def test_voice_failure_leaves_the_page_working(self):
        import tempfile
        from django.test import override_settings
        from . import page
        self.sent()
        with override_settings(CONSULT_AUDIO_DIR=tempfile.mkdtemp()), patch.object(page, "speak", side_effect=RuntimeError("no key")):
            self.assertEqual(self.web.get(f"/c/{self.c.token}/audio/en").status_code, 503)
        self.assertEqual(self.web.get(f"/c/{self.c.token}").status_code, 200)

    def test_old_voice_notes_are_deleted(self):
        import os
        import tempfile
        import time as _t
        from pathlib import Path
        from django.test import override_settings
        root = Path(tempfile.mkdtemp())
        old, new = root / "a-en.wav", root / "b-en.wav"
        old.write_bytes(b"x")
        new.write_bytes(b"x")
        os.utime(old, (_t.time() - 8 * 86400,) * 2)
        with override_settings(CONSULT_AUDIO_DIR=str(root)):
            self.assertEqual(service.clean_audio(), 1)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())

    def test_amounts_are_spoken(self):
        from . import page
        self.assertEqual(page.speakable("sales ₹1.84 L, usually ₹6,400", "en"), "sales 1.84 lakh rupees, usually 6,400 rupees")


class FunnelTests(Base):
    """Five ordinary outlets and one that loses customers."""

    def flow(self, outlet, imp=1000, mv=30, orders=2, first=DAY - timedelta(days=27), last=DAY, platform="zomato", **more):
        for i in range((last - first).days + 1):
            d = first + timedelta(days=i)
            for code, v in (("impressions", imp), ("menu_views", mv), ("delivered_orders", orders)) + tuple(more.items()):
                self.put(outlet, code, d, v, platform)

    def setUp(self):
        self.peers = [self.o1, self.o2] + [BrandOutlet.objects.create(brand=self.brand, outlet_name=f"Peer {i}", area=f"Peer area {i}") for i in range(3)]
        for o in self.peers:
            self.flow(o)
        self.weak = BrandOutlet.objects.create(brand=self.brand, outlet_name="Weak", area="Weak area")

    def compute(self):
        outlets = self.peers + [self.weak]
        return funnel.compute(rules.Data(outlets, DAY), DAY)

    def test_numbers_are_said_plainly(self):
        self.assertEqual((funnel.big(1344202), funnel.big(38211), funnel.big(920)), ("1.34 million", "38,200", "920"))

    def test_leak_at_the_ordering_step_with_what_our_checks_found(self):
        self.flow(self.weak, orders=1)
        for i in (0, 3, 6):
            self.outage(self.weak, DAY - timedelta(days=i))
        f = self.compute()
        self.assertEqual([(x["outlet"], x["stage"]) for x in f["leaks"]], [("Weak area", "order")])
        leak = f["leaks"][0]
        self.assertIn("3.3% of menu opens became orders, against 6.7% at your typical outlet. At that rate, about 28 more orders in 4 weeks.", leak["line"])
        self.assertEqual(leak["evidence"], ["Offline at lunch or dinner on 3 of the last 14 days."])
        self.assertEqual(f["short"], "🔴 Fewer orders from menu opens than your typical outlet at Weak area (Zomato)")
        self.assertEqual(f["focus"], [self.weak.id])
        self.assertEqual(f["lines"][0], "Zomato: 168,000 views, 5,040 menu opens (3%), 308 orders (6.1%).")
        self.assertEqual([x["name"] for x in f["apps"][0]["stages"]], ["Views", "Menu opens", "Orders"])

    def test_every_outlet_is_in_the_heatmap_data_against_the_typical_outlet(self):
        for o in self.peers:
            self.flow(o, orders=2, add_to_cart=12, gross_revenue=1000, discount_given=100)
        self.flow(self.weak, orders=0.6, add_to_cart=12, gross_revenue=1000, discount_given=10)
        f = self.compute()
        by = {x["outlet"]: x for x in f["outlets"]}
        self.assertEqual(len(f["outlets"]), 6)
        weak = by["Weak area"]
        self.assertLess(weak["cells"]["buy"]["ratio"], 0.4)
        self.assertEqual(weak["worst"], min(c["ratio"] for c in weak["cells"].values()))
        self.assertAlmostEqual(weak["discount"], 10 / 1010, places=3)
        self.assertEqual(weak["conv"], weak["cells"]["buy"])
        peer = next(x for x in f["outlets"] if x["outlet"] != "Weak area")
        self.assertAlmostEqual(peer["cells"]["buy"]["ratio"], 1.0, places=2)
        self.assertEqual(f["typical"]["zomato"]["buy"], 0.1667)

    def test_a_three_step_funnel_uses_the_order_step_in_the_heatmap(self):
        self.flow(self.weak, orders=1)
        f = self.compute()
        weak = next(x for x in f["outlets"] if x["outlet"] == "Weak area")
        self.assertIn("order", weak["cells"])
        self.assertNotIn("buy", weak["cells"])


    def test_carts_that_do_not_become_orders_are_a_leak_and_the_discount_is_the_first_reason(self):
        for o in self.peers:
            self.flow(o, orders=2, add_to_cart=12, gross_revenue=1000, discount_given=100)
        self.flow(self.weak, orders=0.6, add_to_cart=12, gross_revenue=1000, discount_given=10)
        f = self.compute()
        leak = f["leaks"][0]
        self.assertEqual((leak["outlet"], leak["stage"]), ("Weak area", "buy"))
        self.assertIn("5% of carts became orders, against 17% at your typical outlet.", leak["line"])
        self.assertTrue(leak["evidence"][0].startswith("Discount: this outlet gives 1 off on every ₹100 of orders, your typical outlet gives 9.1."), leak["evidence"][0])
        self.assertEqual(f["lines"][0], "Zomato: 168,000 views, 5,040 menu opens (3%), 2,020 added to cart (40%), 297 orders (15%).")
        self.assertTrue(any(x.startswith("Zomato: try an offer. Discounts are only 7.8% of order value") for x in f["actions"]), f["actions"])
        self.assertEqual(f["short"], "🔴 Fewer carts turn into orders than your typical outlet at Weak area (Zomato)")

    def test_an_outlet_with_no_discount_at_all_is_told_so(self):
        for o in self.peers:
            self.flow(o, orders=2, add_to_cart=12, gross_revenue=1000, discount_given=100)
        self.flow(self.weak, orders=0.6, add_to_cart=12, gross_revenue=1000, discount_given=0)
        self.assertIn("gives no discount", self.compute()["leaks"][0]["evidence"][0])

    def test_the_funnel_says_which_step_slipped_against_the_four_weeks_before(self):
        for o in self.peers + [self.weak]:
            self.flow(o, orders=3, first=DAY - timedelta(days=55), last=DAY - timedelta(days=28))  # before: 3 orders a day
            self.flow(o, orders=2)  # now: 2 a day
        f = self.compute()
        self.assertEqual(f["apps"][0]["slipped"], "order")
        self.assertTrue(f["actions"][0].startswith("Zomato: fix this first. Menu opens turning into orders fell from 10% to 6.7%."), f["actions"])
        self.assertEqual(f["cards"][0], {"app": "Zomato", "kind": "slip", "title": "Fix this first: menu opens turning into orders", "why": "Fell from 10% to 6.7% against the 4 weeks before.",
                                         "do": "Check delivery time, rating and the offer shown."})

    def test_leak_at_the_menu_opening_step(self):
        self.flow(self.weak, mv=12, orders=1)
        leak = self.compute()["leaks"][0]
        self.assertEqual(leak["stage"], "open")
        self.assertIn("1.2% of people who saw you opened the menu, against 3% at your typical outlet.", leak["line"])

    def test_fewer_people_saw_you_is_judged_against_its_own_past(self):
        self.flow(self.weak, imp=2000, mv=60, orders=4, first=DAY - timedelta(days=55), last=DAY - timedelta(days=28))
        self.flow(self.weak, imp=1000, mv=30, orders=2)
        leak = self.compute()["leaks"][0]
        self.assertEqual(leak["stage"], "seen")
        self.assertIn("1,000 views a day, 2,000 a day in the 3 weeks before.", leak["line"])

    def test_nothing_is_flagged_when_outlets_are_alike_or_there_are_too_few_to_compare(self):
        self.flow(self.weak)
        self.assertEqual(self.compute()["leaks"], [])
        f = funnel.compute(rules.Data(self.peers[:3], DAY), DAY)
        self.assertEqual(f["leaks"], [])

    def test_ads_and_organic_are_split_only_when_the_figures_add_up(self):
        for o in self.peers + [self.weak]:
            self.flow(o, ad_impressions=800, ad_orders=1.5, ad_spend=100, ad_sales=500, gross_revenue=1000)
        ads = self.compute()["apps"][0]["ads"]
        self.assertEqual((ads["split"], round(ads["views"], 2), round(ads["orders"], 2), round(ads["cost"])), (True, 0.8, 0.75, 67))
        self.assertTrue(any("do not cut ads suddenly. They paid for 80% of your views" in x for x in self.compute()["actions"]))
        for o in self.peers + [self.weak]:
            for i in range(28):  # more credited to ads than the outlet sold in all
                self.put(o, "ad_sales", DAY - timedelta(days=i), 5000)
        self.assertFalse(self.compute()["apps"][0]["ads"]["split"])

    def test_the_message_leads_with_the_funnel_and_the_plan_follows_it(self):
        self.flow(self.weak, orders=1)
        for i in (0, 3, 6):
            self.outage(self.weak, DAY - timedelta(days=i))
        c = service.build(self.client_row, DAY)
        self.assertEqual(c.whatsapp_params[1], "🔴 Fewer orders from menu opens than your typical outlet at Weak area (Zomato)")
        self.assertEqual(c.whatsapp_params[2], "🔴 Offline at mealtimes at Weak area (Zomato)")  # the plan is aimed at the weak outlet
        self.assertLess(c.email_text.index("WHAT IS HAPPENING"), c.email_text.index("OUTLETS TO FIX FIRST"))
        self.assertLess(c.email_text.index("OUTLETS TO FIX FIRST"), c.email_text.index("SUGGESTED PLAN"))
        self.assertIn("   - Offline at lunch or dinner on 3 of the last 14 days.", c.email_text)

    def test_missing_photos_are_a_possible_reason_at_both_steps(self):
        self.flow(self.weak, orders=1)
        self.put(self.weak, "menu_images_pct", DAY, 60)
        self.assertEqual(self.compute()["leaks"][0]["evidence"], ["Only 60 of every 100 menu items have a photo."])

    def test_ads_that_earn_little_are_shown_as_a_possible_reason(self):
        self.flow(self.weak, orders=1, ad_spend=200, ad_sales=300)
        leak = self.compute()["leaks"][0]
        self.assertEqual(leak["evidence"], ["Ads: ₹5,600 spent in 4 weeks brought ₹8,400 of sales credited to them, ₹150 for every ₹100."])

    def test_a_plan_nobody_started_gives_way_to_one_aimed_at_the_weak_outlets(self):
        ConsultPlan.objects.create(client=self.client_row, kind="open", platform="zomato", outlets=[{"id": self.o2.id, "name": "Sector 50", "days": 3}],
                                   proposed_on=DAY - timedelta(days=1))
        self.flow(self.weak, orders=1)
        self.put(self.weak, "menu_images_pct", DAY, 60)
        self.put(self.o1, "menu_images_pct", DAY, 100)
        c = service.build(self.client_row, DAY)
        plan = ConsultPlan.objects.get()
        self.assertEqual((plan.kind, [x["id"] for x in plan.outlets]), ("photos", [self.weak.id]))
        self.assertEqual(c.plan["id"], plan.id)

    def test_a_running_plan_is_never_replaced(self):
        ConsultPlan.objects.create(client=self.client_row, kind="open", platform="zomato", outlets=[{"id": self.o2.id, "name": "Sector 50", "days": 3}],
                                   proposed_on=DAY - timedelta(days=3), status="running", started_on=DAY - timedelta(days=2))
        self.flow(self.weak, orders=1)
        self.put(self.weak, "menu_images_pct", DAY, 60)
        self.put(self.o1, "menu_images_pct", DAY, 100)
        service.build(self.client_row, DAY)
        self.assertEqual(ConsultPlan.objects.get().kind, "open")
