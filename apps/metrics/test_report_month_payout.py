"""The report's payouts for a whole month use Zomato's own monthly statement (as the Payouts page does), so they match the
Payouts page on Zomato; other ranges, and outlets without a saved statement, keep what their order lines add up to."""

from datetime import date, datetime, timezone
from decimal import Decimal as D

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils.timezone import now
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet
from apps.payouts.models import PayoutCycle, PayoutMonth, PayoutOrder


class ReportMonthPayoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Greedy", industry=Industry.objects.first())
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Greedy", area="Jalvayu", zomato=ZomatoOutlet.objects.create(res_id="122", name="Z"))
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Greedy", area="Dwarka", zomato=ZomatoOutlet.objects.create(res_id="123", name="Z"))
        for outlet, pay in ((cls.a, "1000"), (cls.b, "500")):
            cycle = PayoutCycle.objects.create(outlet=outlet, platform_id="zomato", start_date=date(2026, 9, 1), end_date=date(2026, 9, 7), status="PAID",
                                               net_payout=D(pay), order_count=1, fetched_at=now(), reconciled_at=now())
            PayoutOrder.objects.create(cycle=cycle, order_id=f"o{outlet.pk}", status="DELIVERED", order_date=datetime(2026, 9, 3, 12, tzinfo=timezone.utc),
                                       net_order_value=D(pay) + 200, net_deductions=D("200"), payout=D(pay))
        # Zomato's monthly statement for Jalvayu: 100 less than its orders (ads taken in the month); Dwarka has none saved
        PayoutMonth.objects.create(outlet=cls.a, res_id="122", month=date(2026, 9, 1), end_date=date(2026, 9, 30), net_payout=D("900"),
                                   order_count=1, breakdown=[], fetched_at=now())
        cls.api = APIClient()
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def payouts(self, start, end):
        self.api.force_authenticate(self.user)
        r = self.api.get(f"/api/brands/{self.brand.id}/report?start={start}&end={end}&modules=payouts")
        self.assertEqual(r.status_code, 200)
        sec = next(s for s in r.json()["sections"] if s["key"] == "payouts")
        return sec, {row["name"].split(" · ")[-1]: row for row in sec["rows"]}

    def test_a_whole_month_shows_zomatos_monthly_payout(self):
        sec, rows = self.payouts("2026-09-01", "2026-09-30")
        jal = next(v for k, v in rows.items() if "Jalvayu" in k)
        dwa = next(v for k, v in rows.items() if "Dwarka" in k)
        self.assertEqual((jal["payout"], jal["deductions"], jal["net_order_value"]), (900.0, 300.0, 1200.0))  # still net - deductions = payout
        self.assertEqual(dwa["payout"], 500.0)  # no statement saved: its orders
        self.assertEqual(sec["total"]["payout"], 1400.0)
        self.assertIn("monthly statement", sec["title"])

    def test_part_of_a_month_keeps_the_order_lines(self):
        sec, rows = self.payouts("2026-09-01", "2026-09-15")
        self.assertEqual(sec["total"]["payout"], 1500.0)
        self.assertNotIn("monthly statement", sec["title"])

    def test_the_short_report_uses_it_too(self):
        self.api.force_authenticate(self.user)
        r = self.api.get(f"/api/brands/{self.brand.id}/report?start=2026-09-01&end=2026-09-30").json()
        zomato = next(p for p in r["compact"]["platforms"] if p["code"] == "zomato")
        self.assertEqual(zomato["pay"]["payout"], 1400.0)
        self.assertEqual(sorted(o["payout"] for o in r["compact"]["outlets"]), [500.0, 900.0])

    def test_the_pdf_builds(self):
        self.api.force_authenticate(self.user)
        r = self.api.get(f"/api/brands/{self.brand.id}/report/pdf?start=2026-09-01&end=2026-09-30")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b"%PDF"))
