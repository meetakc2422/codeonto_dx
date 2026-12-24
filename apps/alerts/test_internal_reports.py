from datetime import date, datetime, time, timedelta, timezone as tz
from unittest.mock import patch

from django.contrib.auth import get_user_model
import tempfile
from io import BytesIO

from django.test import TestCase, override_settings
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet

from . import internal_reports as ir
from .models import InternalReport, InternalReportRecipient, InternalReportSend, SalesSnapshot
from .notify import IST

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
        InternalReportRecipient.objects.create(report=cls.report, name="Akash", phone="919800000001")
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
        InternalReportRecipient.objects.create(report=self.report, phone="919800000002")
        InternalReportRecipient.objects.create(report=self.report, phone="919800000003", is_active=False)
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
        outlets = [[c.value for c in r] for r in load_workbook(BytesIO(ir.excel_bytes(DAY, True)))["Outlets"].iter_rows()]
        self.assertEqual(outlets[1][4:8], [None, None, None, 3000])  # held back in the Excel too, as blanks and not zeros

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

    def test_a_stray_missing_outlet_is_mentioned_not_blocking(self):
        f = {"missing": 7, "expected": 380, "outlets": 373, "sales": 1.0, "orders": 1, "aov": 1, "trading": 1, "rejecting": 0, "taken_at": at(19, 50)}
        self.assertTrue(ir.whole(f))
        self.assertFalse(ir.whole({**f, "missing": 8}))
        with patch.object(ir, "platform_figures", side_effect=lambda d, p: f if p == "zomato" else None):
            self.assertIn("Zomato: 7 of 380 outlets could not be read", ir.compose(DAY)["params"][3])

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
        add = c.post("/api/staff/reports-control/daily_sales/recipients", {"name": "Ops", "phone": "98765 43210"}, format="json")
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

    def test_excel_is_brand_wise_and_outlet_wise_with_both_platforms_side_by_side(self):
        self.both()
        wb = load_workbook(BytesIO(ir.excel_bytes(DAY)))
        self.assertEqual(wb.sheetnames, ["Brands", "Outlets", "Notes"])
        b = [[c.value for c in r] for r in wb["Brands"].iter_rows()]
        self.assertEqual(b[0], ["Client", "Brand", "Outlets read", "Zomato sales", "Zomato orders", "Zomato AOV", "Swiggy net sales", "Swiggy orders", "Swiggy AOV"])
        self.assertEqual(b[1], ["Alpha", "A1", 2, 15000, 20, 750, 3000, 6, 500])   # the closed outlet is left out
        self.assertEqual(b[2][:3], ["All brands", None, 2])
        o = [[c.value for c in r] for r in wb["Outlets"].iter_rows()]
        self.assertEqual(o[0][-2:], ["Zomato rejection %", "Swiggy cancelled orders"])
        self.assertEqual([r[2] for r in o[1:]], ["One", "Two"])
        self.assertEqual(o[1][4:], [10000, 20, 500, 3000, 6, 500, 5, 1])
        self.assertIsNone(o[2][-1])  # Swiggy never read this outlet

    @patch.object(ir, "_whatsapp", return_value=None)
    def test_the_message_carries_a_link_to_that_excel(self, send):
        self.both()
        InternalReport.objects.filter(pk=self.report.pk).update(is_active=True)
        ir.run(at(20, 0))
        link = send.call_args.args[2][4]
        self.assertRegex(link, r"/r/[\w-]{20,}$")
        self.assertEqual(len(send.call_args.args[2]), 5)
