from datetime import date, datetime, time, timedelta, timezone as tz
from unittest.mock import patch

from django.contrib.auth import get_user_model
import tempfile

from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from . import internal_reports as ir
from .models import InternalReport, InternalReportRecipient, InternalReportSend, SalesSnapshot
from .notify import IST
from .sales_pdf import build_sales_pdf

DAY = date(2026, 12, 21)


def at(h, m=0):
    return datetime(2026, 12, 21, h, m, tzinfo=IST)


@override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp())
class InternalReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        client = Client.objects.create(name="Alpha")
        brand = Brand.objects.create(client=client, name="A1", industry=industry)
        cls.o1 = BrandOutlet.objects.create(brand=brand, outlet_name="One")
        cls.o2 = BrandOutlet.objects.create(brand=brand, outlet_name="Two")
        cls.gone = BrandOutlet.objects.create(brand=brand, outlet_name="Closed", is_active=False)
        cls.report = ir.reports()[0]
        InternalReportRecipient.objects.create(report=cls.report, name="Akash", phone="919800000001", all_brands=True)
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)
        cls.plain = get_user_model().objects.create_user("client", password="x")

    def snap(self, outlet, platform, sales, orders, when=None, **extra):
        return SalesSnapshot.objects.create(outlet=outlet, platform=platform, day=DAY, taken_at=when or at(19, 50), sales=sales, orders=orders,
                                            aov=(sales / orders) if orders else 0, **extra)

    def both(self, when=None):
        self.snap(self.o1, "zomato", 10000, 20, when, rejection_pct=5)
        self.snap(self.o2, "zomato", 5000, 0, when, rejection_pct=0)
        self.snap(self.gone, "zomato", 99999, 99, when)  # a closed outlet is not counted
        self.snap(self.o1, "swiggy", 3000, 6, when, cancelled=1, cancelled_loss=450)

    def test_report_exists_switched_off_with_a_time(self):
        self.assertEqual((self.report.slug, self.report.is_active, self.report.send_time), ("daily_sales", False, time(20, 0)))

    def test_totals_per_platform_over_active_outlets(self):
        self.both()
        c = ir.compose(DAY)
        self.assertEqual((c["zomato"]["sales"], c["zomato"]["orders"], c["zomato"]["outlets"], c["zomato"]["trading"]), (15000, 20, 2, 1))
        self.assertEqual(c["zomato"]["rejecting"], 1)
        self.assertEqual((c["swiggy"]["sales"], c["swiggy"]["cancelled"], c["swiggy"]["loss"]), (3000, 1, 450))
        self.assertIn("₹15,000 · 20 orders · AOV ₹750 · 1 of 2 outlets trading · 1 outlet(s) with rejected orders", c["params"][1])
        self.assertIn("1 cancelled (₹450 lost)", c["params"][2])
        self.assertIn("each app's own figure", c["params"][3])
        self.assertTrue(c["params"][0].startswith("21 Dec, 07:50 pm") or c["params"][0].startswith("21 Dec, 7:50 pm"))

    def test_a_platform_with_nothing_read_says_so(self):
        self.snap(self.o1, "zomato", 1000, 2)
        self.assertEqual(ir.compose(DAY)["params"][2], "figures not available")

    def test_figures_from_before_the_evening_are_flagged(self):
        self.both(when=at(14, 5))
        self.assertIn("figures are from 2:05 PM", ir.compose(DAY)["params"][3])

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_not_sent_while_off_or_before_the_time(self, send):
        self.both()
        self.assertEqual(ir.run(at(20, 5)), [])  # off
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.assertEqual(ir.run(at(19, 59)), [])
        send.assert_not_called()

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_sent_once_a_day_to_each_active_number(self, send):
        self.both()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        InternalReportRecipient.objects.create(report=self.report, phone="919800000002", all_brands=True)
        InternalReportRecipient.objects.create(report=self.report, phone="919800000003", all_brands=True, is_active=False)
        ir.run(at(20, 0))
        ir.run(at(20, 5))
        self.assertEqual(sorted(c.args[0] for c in send.call_args_list), ["919800000001", "919800000002"])
        self.assertEqual(self.report.sends.filter(status="sent").count(), 2)

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_waits_for_a_missing_platform_then_sends_without_it(self, send):
        self.snap(self.o1, "zomato", 1000, 2)
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.assertIn("waiting for swiggy", ir.run(at(20, 10))[0])
        send.assert_not_called()
        ir.run(at(20, 31))
        self.assertEqual(send.call_args.args[2][2], "figures not available")

    def usual(self, *outlets):
        """What was read yesterday, so what today's reading should have."""
        for i, o in enumerate(outlets):
            o.zomato = ZomatoOutlet.objects.create(res_id=str(900 + i), name="x")
            o.save()
            SalesSnapshot.objects.create(outlet=o, platform="zomato", day=DAY - timedelta(days=1), taken_at=at(19, 50) - timedelta(days=1), sales=1, orders=1)

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_a_total_with_a_logins_outlets_missing_is_never_sent(self, send):
        self.usual(self.o1, self.o2)
        self.snap(self.o1, "zomato", 10000, 20)
        self.snap(self.o1, "swiggy", 3000, 6)
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.assertIn("waiting for zomato", ir.run(at(20, 0))[0])
        ir.run(at(20, 31))
        params = send.call_args.args[2]
        self.assertEqual(params[1], "figures not available, only 1 of 2 outlets could be read")
        self.assertIn("₹3,000", params[2])
        self.assertNotIn("10,000", " ".join(params))
        outlet = ir.pdf_data(DAY, final=True)["brands"][0]["outlets"][0]
        self.assertEqual((outlet["zomato"]["sales"], outlet["swiggy"]["sales"]), (None, 3000))  # held back in the PDF too, as a blank and not zero

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_an_outlet_left_over_from_an_earlier_reading_counts_as_missing_until_read_again(self, send):
        self.usual(self.o1, self.o2)
        self.snap(self.o1, "zomato", 10000, 20)
        old = self.snap(self.o2, "zomato", 700, 1, at(11, 20))
        self.snap(self.o1, "swiggy", 3000, 6)
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.assertIn("waiting for zomato", ir.run(at(20, 0))[0])
        SalesSnapshot.objects.filter(pk=old.pk).update(sales=5000, taken_at=at(20, 15))
        ir.run(at(20, 20))
        self.assertIn("₹15,000", send.call_args.args[2][1])

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_the_real_send_never_uses_a_daytime_reading_but_a_test_does(self, send):
        self.both(when=at(11, 20))
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        ir.send_test(self.report, "919800000001", at(11, 25))
        self.assertIn("₹15,000", send.call_args.args[2][1])
        ir.run(at(20, 31))
        self.assertEqual(send.call_args.args[2][1], "figures not available, last read at 11:20 AM")

    def test_up_to_a_fifth_missing_is_sent_and_named_more_is_held_back(self):
        f = {"missing": 36, "expected": 180, "outlets": 144}
        self.assertTrue(ir.whole(f))
        self.assertFalse(ir.whole({**f, "missing": 37}))
        many = [BrandOutlet.objects.create(brand=self.o1.brand, outlet_name=f"Shop {i}", area="Koramangala" if i < 2 else f"Area {i}") for i in range(10)]
        self.usual(*many)
        for o in many[2:]:
            self.snap(o, "zomato", 1000, 2)
        c = ir.compose(DAY, final=True)
        self.assertIn("₹8,000", c["params"][1])
        self.assertNotIn("zomato", c["waiting"])
        self.assertIn(f"Zomato: 2 of 10 outlets could not be read and are not counted: {self.o1.brand.name} Koramangala (2).", c["params"][3])
        SalesSnapshot.objects.filter(outlet=many[2], day=DAY).delete()
        c = ir.compose(DAY, final=True)
        self.assertEqual(c["params"][1], "figures not available, only 7 of 10 outlets could be read")
        self.assertNotIn("could not be read", c["params"][3])

    def test_a_long_list_of_missing_outlets_is_cut_short(self):
        ids = {BrandOutlet.objects.create(brand=self.o1.brand, outlet_name="S", area=f"Area {i}").id for i in range(9)}
        self.assertTrue(ir._outlet_names(ids).endswith("Area 5 and 3 more"))

    @patch.object(ir, "_whatsapp", return_value="HTTP 400: nope")
    def test_failures_are_logged_and_retried_a_few_times_only(self, send):
        self.both()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        for m in (0, 5, 10, 15, 20):
            ir.run(at(20, m))
        self.assertEqual(send.call_count, 3)
        self.assertEqual(self.report.sends.filter(status="failed").count(), 3)

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_a_test_send_does_not_count_as_the_days_send(self, send):
        self.both()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.assertIsNone(ir.send_test(self.report, "919800000001", at(20, 1)))
        self.assertEqual(self.report.sends.get().status, "test")
        ir.run(at(20, 2))
        self.assertEqual(send.call_count, 2)

    def test_api_staff_only_and_controls(self):
        c = APIClient()
        c.force_authenticate(self.plain)
        self.assertEqual(c.get("/api/staff/reports-control").status_code, 403)
        c.force_authenticate(self.user)
        body = c.get("/api/staff/reports-control").json()
        self.assertEqual(body["reports"][0]["recipients"][0]["phone"], "919800000001")
        self.assertFalse(body["reports"][0]["zomato"]["read"])
        r = c.patch("/api/staff/reports-control/daily_sales", {"is_active": True, "send_time": "20:30"}, format="json")
        self.assertEqual((r.status_code, r.json()["send_time"], r.json()["is_active"]), (200, "20:30", True))
        self.assertEqual(c.patch("/api/staff/reports-control/daily_sales", {"send_time": "late"}, format="json").status_code, 400)
        add = c.post("/api/staff/reports-control/daily_sales/recipients", {"name": "Ops", "phone": "98765 43210", "all_brands": True}, format="json")
        self.assertEqual(add.status_code, 201)
        self.assertIn("919876543210", [p["phone"] for p in add.json()["recipients"]])
        self.assertEqual(c.post("/api/staff/reports-control/daily_sales/recipients", {"phone": "123"}, format="json").status_code, 400)
        self.assertEqual(c.post("/api/staff/reports-control/daily_sales/test", {"phone": "919999999999"}, format="json").status_code, 400)

    def test_cannot_switch_on_without_a_number_and_removing_the_last_switches_off(self):
        InternalReportRecipient.objects.all().delete()
        c = APIClient()
        c.force_authenticate(self.user)
        self.assertEqual(c.patch("/api/staff/reports-control/daily_sales", {"is_active": True}, format="json").status_code, 400)
        p = InternalReportRecipient.objects.create(report=self.report, phone="919800000009")
        c.patch("/api/staff/reports-control/daily_sales", {"is_active": True}, format="json")
        c.delete(f"/api/staff/reports-control/daily_sales/recipients/{p.id}")
        self.assertFalse(InternalReport.objects.get(pk=self.report.pk).is_active)

    # ---- each number gets its own brands ----

    def second_brand(self):
        b2 = Brand.objects.create(client=Client.objects.create(name="Beta"), name="B2", industry=Industry.objects.first())
        o = BrandOutlet.objects.create(brand=b2, outlet_name="Three", zomato=ZomatoOutlet.objects.create(res_id="777", name="x"))
        self.snap(o, "zomato", 7000, 10)
        return b2

    def person(self, phone, *brands):
        p = InternalReportRecipient.objects.create(report=self.report, phone=phone)
        p.brands.set(brands)
        return p

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_each_number_gets_only_its_own_brands(self, send):
        self.both()
        b2 = self.second_brand()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.person("919800000002", self.o1.brand)
        self.person("919800000003", b2)
        self.person("919800000004")  # nothing picked: gets nothing, never everything
        said = ir.run(at(20, 0))
        got = {c.args[0]: c.args[2] for c in send.call_args_list}
        self.assertEqual(sorted(got), ["919800000001", "919800000002", "919800000003"])
        self.assertTrue(any("no brands picked for 919800000004" in x for x in said))
        self.assertIn("₹22,000", got["919800000001"][1])
        self.assertIn("₹15,000", got["919800000002"][1])
        self.assertTrue(got["919800000002"][0].startswith("A1, 21 Dec"))
        self.assertIn("₹7,000", got["919800000003"][1])
        self.assertEqual(got["919800000003"][2], "no outlets on this app")  # not on Swiggy: sent on time, not held until 20:30
        self.assertEqual(len({p[4] for p in got.values()}), 3)  # three different PDFs

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_one_brands_missing_outlets_hold_back_only_the_people_who_get_it(self, send):
        self.usual(self.o1, self.o2)
        self.snap(self.o1, "zomato", 10000, 20)
        self.snap(self.o1, "swiggy", 3000, 6)
        b2 = self.second_brand()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        self.person("919800000003", b2)
        ir.run(at(20, 0))
        self.assertEqual([c.args[0] for c in send.call_args_list], ["919800000003"])
        ir.run(at(20, 31))
        self.assertEqual(sorted(c.args[0] for c in send.call_args_list), ["919800000001", "919800000003"])

    def test_the_pdf_has_overall_brand_and_outlet_figures_of_those_brands_only(self):
        self.both()
        b2 = self.second_brand()
        d = ir.pdf_data(DAY)
        self.assertEqual((d["title"], [b["brand"] for b in d["brands"]]), ("All brands", ["A1", "B2"]))
        self.assertEqual([o["figures"]["sales"] for o in d["overall"]], [22000, 3000])
        self.assertEqual(sum(b["zomato"]["sales"] for b in d["brands"]), 22000)  # the brands add up to the overall figure
        one = ir.pdf_data(DAY, (self.o1.brand_id,))
        a1 = one["brands"][0]
        self.assertEqual((one["title"], len(one["brands"])), ("A1", 1))
        self.assertEqual([o["name"] for o in a1["outlets"]], ["One", "Two"])  # highest sales first, the closed outlet left out
        self.assertEqual(a1["zomato"], {"sales": 15000, "orders": 20, "aov": 750})
        self.assertEqual((a1["outlets"][0]["rejected"], a1["outlets"][0]["cancelled"]), (5, 1))
        self.assertIsNone(a1["outlets"][1]["swiggy"]["sales"])  # Swiggy never read this outlet: blank, not zero
        self.assertNotIn("B2", str(one))
        for data in (d, one, ir.pdf_data(DAY, (b2.id,)), ir.pdf_data(DAY - timedelta(days=9))):
            self.assertTrue(build_sales_pdf(data).startswith(b"%PDF"))

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_the_message_carries_a_link_to_that_pdf(self, send):
        self.both()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        ir.run(at(20, 0))
        link = send.call_args.args[2][4]
        self.assertRegex(link, r"/r/[\w-]{20,}$")
        self.assertEqual(len(send.call_args.args[2]), 5)
        r = self.client.get("/r/" + link.rsplit("/", 1)[1])
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "application/pdf"))

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_brands_are_picked_and_changed_on_the_page(self, send):
        b2 = self.second_brand()
        c = APIClient()
        c.force_authenticate(self.user)
        base = "/api/staff/reports-control/daily_sales"
        self.assertEqual([b["name"] for b in c.get("/api/staff/reports-control").json()["brands"]], ["A1", "B2"])
        self.assertEqual(c.post(f"{base}/recipients", {"phone": "9876543210"}, format="json").status_code, 400)  # brands must be chosen
        self.assertEqual(c.post(f"{base}/recipients", {"phone": "9876543210", "brands": [999999, "x"]}, format="json").status_code, 400)
        p = c.post(f"{base}/recipients", {"phone": "9876543210", "brands": [b2.id]}, format="json").json()["recipients"][-1]
        self.assertEqual((p["all_brands"], [b["name"] for b in p["brands"]]), (False, ["B2"]))
        url = f"{base}/recipients/{p['id']}"
        self.assertEqual(c.patch(url, {"brands": []}, format="json").status_code, 400)
        p = c.patch(url, {"brands": [self.o1.brand_id, b2.id]}, format="json").json()["recipients"][-1]
        self.assertEqual(len(p["brands"]), 2)
        m = c.post(f"{url}/message", {}, format="json").json()
        self.assertIn("A1 and B2", m["message"])
        self.assertRegex(m["pdf"], r"/r/[\w-]{20,}$")
        send.assert_not_called()
        c.force_authenticate(self.plain)
        self.assertEqual((c.patch(url, {"all_brands": True}, format="json").status_code, c.post(f"{url}/message").status_code), (403, 403))
