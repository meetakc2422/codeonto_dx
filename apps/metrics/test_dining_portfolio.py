from datetime import date, datetime, timedelta, timezone as tz
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.metrics import portfolio
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet
from apps.payouts.models import DiningPayoutTransaction, DiningReportRead

IST = tz(timedelta(hours=5, minutes=30))
DEC, REF, TODAY = date(2026, 12, 1), date(2026, 12, 16), date(2026, 12, 19)  # a Wednesday


class DiningPortfolioTests(TestCase):
    """Dine-in sales on the portfolio sheet, from the bills of Zomato's emailed report."""

    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        cls.a, cls.b, demo = Client.objects.create(name="Alpha"), Client.objects.create(name="Beta"), Client.objects.create(name="Demo", is_demo=True)

        def outlet(client, res, dining=True):
            z = ZomatoOutlet.objects.create(res_id=res, name=res, is_active=True, is_dining=dining)
            return BrandOutlet.objects.create(brand=Brand.objects.create(client=client, name=f"B{res}", industry=industry), outlet_name=f"O{res}", zomato=z)

        cls.o1, cls.o2, cls.unread, cls.other, cls.demo_o = outlet(cls.a, "1"), outlet(cls.a, "2"), outlet(cls.b, "3"), outlet(cls.b, "4", dining=False), outlet(demo, "5")
        cls.n = 0
        cls.read("1", date(2026, 11, 1), date(2026, 12, 18))
        cls.read("2", date(2026, 11, 1), date(2026, 12, 18), skip=date(2026, 12, 15))
        cls.read("5", date(2026, 12, 1), date(2026, 12, 18))
        cls.bill("1", datetime(2026, 12, 16, 21, 0), 1000, 100)
        cls.bill("1", datetime(2026, 12, 16, 0, 30), 500, 50)     # half past midnight in India is still 15 Dec in UTC
        cls.bill("1", datetime(2026, 12, 16, 22, 0), -200, -20, kind="refund")
        cls.bill("1", datetime(2026, 12, 16, 23, 0), 100, 0, type="Forfeited amount")
        cls.bill("2", datetime(2026, 12, 15, 20, 0), 999, 0)      # on a day whose report was not read in full
        cls.bill("2", datetime(2026, 12, 9, 20, 0), 700, 0)
        cls.bill("5", datetime(2026, 12, 16, 20, 0), 7777, 0)
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    @classmethod
    def read(cls, res, start, end, skip=None):
        DiningReportRead.objects.bulk_create(DiningReportRead(res_id=res, day=start + timedelta(days=i), read_at=timezone.now())
                                             for i in range((end - start).days + 1) if start + timedelta(days=i) != skip)

    @classmethod
    def bill(cls, res, at, amount, discount, kind="sale", type="Walk-in & Pay"):
        cls.n += 1
        DiningPayoutTransaction.objects.create(res_id=res, transaction_id=str(cls.n), occurred_at=at.replace(tzinfo=IST), bill_amount=Decimal(amount),
                                               instant_discount=Decimal(discount), kind=kind, transaction_type=type)

    def sheet(self, **kw):
        return portfolio.build(DEC, REF, today=TODAY, dining=True, **kw)

    def at(self, d, entry, metric, day):
        return entry["series"][metric][d["days"].index(day)]

    def test_a_day_of_bills(self):
        d = self.sheet()
        self.assertEqual([c["name"] for c in d["clients"]], ["Alpha"])  # no demo client
        alpha = d["clients"][0]
        self.assertEqual({m: self.at(d, alpha, m, "2026-12-16") for m in d["metrics"]},
                         {"gross_sales": 1400, "discounts": 130, "net_sales": 1270, "bills": 2})  # the refund and the forfeited booking are money, not bills

    def test_a_read_day_without_bills_is_zero_and_an_unread_one_is_empty(self):
        d = self.sheet()
        one, two = d["clients"][0]["outlets"]
        self.assertEqual(self.at(d, one, "net_sales", "2026-12-14"), 0)
        self.assertIsNone(self.at(d, two, "net_sales", "2026-12-15"))  # though a bill of that day is known
        self.assertIsNone(self.at(d, d["clients"][0], "net_sales", "2026-12-19"))  # today
        i = d["days"].index("2026-12-15")
        self.assertEqual((d["clients"][0]["series"]["_read"][i], d["clients"][0]["series"]["_of"]), (1, 2))

    def test_outlets_never_read_are_named(self):
        self.assertEqual([(o["client"], o["res_id"]) for o in self.sheet()["unread"]], [("Beta", "3")])
        self.assertEqual(self.sheet(only={self.o1.id})["unread"], [])

    def test_changes_need_the_same_outlets_on_both_sides(self):
        # the week so far (Mon-Wed) misses one outlet on one day: half a day of three, more than a tenth
        d = self.sheet()
        s = d["clients"][0]["series"]
        self.assertAlmostEqual(portfolio._span(s, "net_sales", None, "inr", d["week_from"], d["ref_index"])[1], 2.5)
        f = portfolio.figures(s, d["days"], "net_sales", None, "inr", d["ref_index"], d["week_from"], d["month_from"])
        self.assertEqual((f[5], f[6], f[7]), (1270, 700, None))
        one = d["clients"][0]["outlets"][0]["series"]
        self.assertIsNone(portfolio.figures(one, d["days"], "net_sales", None, "inr", d["ref_index"], d["week_from"], d["month_from"])[7])  # nothing sold before: no percentage

    def test_page_and_excel(self):
        c = APIClient()
        self.assertIn(c.get("/api/staff/portfolio", {"side": "dining"}).status_code, (401, 403))
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio", {"side": "dining", "month": "2026-12", "date": "2026-12-16"}).json()
        self.assertEqual(r["metrics"], portfolio.DINING_METRICS)
        self.assertEqual({o["id"] for x in r["options"] for b in x["brands"] for o in b["outlets"]}, {self.o1.id, self.o2.id, self.unread.id})
        self.assertEqual(c.get("/api/staff/portfolio", {"side": "x"}).status_code, 400)
        r = c.get("/api/staff/portfolio/xlsx", {"side": "dining", "month": "2026-12", "date": "2026-12-16"})
        self.assertIn("dining-sales_2026-12-16.xlsx", r["Content-Disposition"])
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Net sales", "Gross sales", "Bills", "Average bill", "Discounts", "Discount % of gross sales", "Not read"])
        rows = list(wb["Net sales"].iter_rows(values_only=True))
        self.assertEqual((rows[1][0], rows[1][7], rows[2][0], rows[2][7]), ("All clients (1)", 1270, "Alpha", 1270))
        self.assertEqual([x[2] for x in wb["Not read"].iter_rows(values_only=True)], ["Zomato ID", "3"])
