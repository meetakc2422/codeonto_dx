"""Monthly net sales targets by res ID (targets.py)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi, Platform
from apps.metrics import targets
from apps.metrics.models import MetricDaily, SalesTarget
from apps.metrics.portfolio import month_days
from apps.outlets.models import Brand, BrandOutlet, Client, SwiggyOutlet, ZomatoOutlet

JAN = date(2027, 1, 1)  # a Friday


class Spread(SimpleTestCase):
    def test_the_days_add_up_and_follow_the_weekday(self):
        days = month_days(JAN)
        got = targets.spread(600000, days, None, [0.7, 0.9, 0.9, 1, 1.1, 1.3, 1.1])
        self.assertAlmostEqual(sum(got), 600000, places=2)
        self.assertAlmostEqual(got[1] / got[3], 1.3 / 0.7, places=3)  # Saturday the 2nd against Monday the 4th
        even = targets.spread(100000, days, None, None)
        self.assertAlmostEqual(sum(even), 100000, places=2)
        self.assertLess(max(even) - min(even), 0.2)

    def test_an_outlets_own_pattern_is_blended_with_the_shared_one(self):
        got = targets.spread(3100, month_days(JAN), [0.5, 1, 1, 1, 1, 1.5, 1], [1.0] * 7)
        self.assertAlmostEqual(got[1] / got[3], 1.25 / 0.75, places=2)

    def test_too_little_history_gives_no_pattern(self):
        day = lambda i: date(2026, 12, 1) + timedelta(i)
        self.assertIsNone(targets._shape([{day(i): 100 for i in range(10)}]))
        self.assertIsNone(targets._shape([{day(i): 0 for i in range(28)}]))
        self.assertEqual(targets._shape([{day(i): 100 for i in range(28)}]), [1.0] * 7)


class Progress(SimpleTestCase):
    def test_a_shortfall_is_spread_over_the_days_left(self):
        p = targets.progress([100.0] * 10, [100.0] * 5 + [0] * 5, [80.0] * 5 + [None] * 5, 5)
        self.assertEqual((p["due"], p["sold"], p["pct"], p["last_pct"]), (500, 400, 80.0, 80.0))
        self.assertEqual((p["need_day"], p["plan_day"], p["likely"]), (120, 100, 800))
        self.assertEqual(p["days"][5], [100.0, None, 120.0, None])
        self.assertEqual(p["days"][0], [100.0, 80.0, None, 100.0])

    def test_a_day_without_sales_figures_is_not_a_zero(self):
        p = targets.progress([100.0] * 4, [100.0, 0, 0, 0], [90.0, None, None, None], 2)
        self.assertEqual((p["pct"], p["last_sold"], p["last_pct"], p["need_day"]), (90.0, None, None, 105))
        self.assertIsNone(p["likely"])  # one day is no basis

    def test_target_reached_before_the_start_and_after_the_end(self):
        self.assertEqual(targets.progress([10.0] * 4, [10.0] * 2 + [0] * 2, [30.0, 30.0, None, None], 2)["need_day"], 0)
        p = targets.progress([10.0] * 3, [0.0] * 3, [None] * 3, 0)
        self.assertEqual((p["target"], p["pct"], p["last_target"], p["need_day"], p["likely"]), (30, None, None, None, None))
        p = targets.progress([10.0] * 3, [10.0] * 3, [5.0] * 3, 3)
        self.assertEqual((p["pct"], p["need_day"], p["likely"]), (50.0, None, 15))


class Cells(SimpleTestCase):
    def test_months_and_amounts_as_people_type_them(self):
        for v in ("Jan 2027", "January 2027", "2027-01", "01/2027", "Jan-27", datetime(2027, 1, 1)):
            self.assertEqual(targets._month(v), JAN, v)
        for v in ("", "soon", datetime(2027, 1, 27)):
            self.assertIsNone(targets._month(v), v)
        for v in ("6,00,000", "₹6,00,000", 600000, 600000.0, "Rs. 600000"):
            self.assertEqual(targets._amount(v), 600000, v)
        for v in ("6 lakh", -5, "abc", True, "nan"):
            self.assertIsNone(targets._amount(v), v)


class Page(TestCase):
    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        make = lambda client, name, z=None, s=None: BrandOutlet.objects.create(
            brand=Brand.objects.create(client=client, name=name, industry=industry), outlet_name=name, area=name,
            zomato=z and ZomatoOutlet.objects.create(pk=z), swiggy=s and SwiggyOutlet.objects.create(pk=s))
        cls.a = make(Client.objects.create(name="Alpha", team="team_a"), "A", "111", "222")
        cls.b = make(Client.objects.create(name="Beta"), "B", "333")
        cls.demo = make(Client.objects.create(name="Demo", is_demo=True), "D", "999")
        cls.kpi = {k.code: k for k in Kpi.objects.filter(code__in=["gross_revenue", "net_revenue"])}
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)
        cls.plain = get_user_model().objects.create_user("client", password="x")

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.staff)

    def sold(self, outlet, app, day, value):
        MetricDaily.objects.create(outlet=outlet, platform=Platform.objects.get(code=app), kpi=self.kpi["gross_revenue" if app == "zomato" else "net_revenue"], metric_date=day, value=Decimal(value))

    def upload(self, *rows, head=("App", "Res ID", "Month", "Net sales target")):
        wb = Workbook()
        for r in (head, *rows):
            wb.active.append(r)
        buf = BytesIO()
        wb.save(buf)
        return self.api.post("/api/staff/targets?month=2027-01", {"file": SimpleUploadedFile("t.xlsx", buf.getvalue())}, format="multipart")

    def saved(self):
        return {(t.outlet.brand.name, t.platform_id): int(t.amount) for t in SalesTarget.objects.filter(month=JAN)}

    def test_upload_saves_what_it_knows_and_names_the_rest(self):
        r = self.upload(("Zomato", 111, "Jan 2027", "6,00,000"), ("Swiggy", "222", "", 400000), ("Zomato", "333", "Jan 2027", None), ("Zomato", "222", "Jan 2027", 5),
                        ("Zomato", "999", "Jan 2027", 5), ("Zomato", "333", "Jan 2027", "lots")).json()
        self.assertEqual((r["saved"], r["blank"], len(r["problems"])), (2, 1, 3))
        self.assertIn("Row 5: res ID 222 is not linked to an outlet on Zomato", r["problems"])
        self.assertEqual(self.saved(), {("A", "zomato"): 600000, ("A", "swiggy"): 400000})
        self.upload(("Zomato", "111", "Jan 2027", 700000), ("Swiggy", "222", "Jan 2027", 0), ("Zomato", "333", "Jan 2027", 5), ("Zomato", "333", "Jan 2027", 6), ("Zomato", "333", "Jan 2027", 5))
        self.assertEqual(self.saved(), {("A", "zomato"): 700000})  # replaced, removed by 0, and two different figures are not guessed

    def test_a_file_that_is_no_target_sheet_is_refused(self):
        self.assertEqual(self.upload(("x",), head=("Name",)).status_code, 400)
        self.assertEqual(self.api.post("/api/staff/targets", {"file": SimpleUploadedFile("t.xlsx", b"hello")}, format="multipart").status_code, 400)
        self.assertEqual(self.api.post("/api/staff/targets").status_code, 400)

    def test_the_downloaded_sheet_can_be_filled_and_uploaded(self):
        self.upload(("Zomato", "111", "Jan 2027", 600000))
        wb = load_workbook(BytesIO(self.api.get("/api/staff/targets/sheet?month=2027-01").content))
        rows = [[c.value for c in r] for r in wb.active.iter_rows(min_row=2)]
        self.assertEqual([(r[4], r[5], r[6], r[7]) for r in rows], [("Zomato", "111", "Jan 2027", 600000), ("Swiggy", "222", "Jan 2027", None), ("Zomato", "333", "Jan 2027", None)])
        wb.active["H4"] = 90000
        buf = BytesIO()
        wb.save(buf)
        r = self.api.post("/api/staff/targets", {"file": SimpleUploadedFile("t.xlsx", buf.getvalue())}, format="multipart").json()
        self.assertEqual((r["saved"], r["blank"], r["problems"], r["months"]), (2, 1, [], ["2027-01"]))

    def test_progress_adds_outlets_up_and_ignores_today_and_the_demo_client(self):
        self.upload(("Zomato", "111", "Jan 2027", 310000), ("Swiggy", "222", "Jan 2027", 310000), ("Zomato", "333", "Jan 2027", 31000))
        SalesTarget.objects.create(outlet=self.demo, platform_id="zomato", month=JAN, amount=5)
        for d in (1, 2, 3):
            self.sold(self.a, "zomato", date(2027, 1, d), 8000)
        self.sold(self.a, "swiggy", date(2027, 1, 1), 10000)
        self.sold(self.demo, "zomato", date(2027, 1, 1), 10000)
        d = targets.build(JAN, today=date(2027, 1, 3))
        self.assertEqual((d["elapsed"], [c["name"] for c in d["clients"]]), (2, ["Alpha", "Beta"]))
        alpha = d["clients"][0]
        self.assertEqual((alpha["target"], alpha["due"], alpha["sold"], alpha["pct"], alpha["missing"]), (620000, 30000, 26000, 86.7, 1))
        self.assertEqual((alpha["last_target"], alpha["last_sold"]), (10000, 8000))  # Swiggy's 2 January is not in yet
        self.assertEqual((d["clients"][1]["pct"], d["clients"][1]["missing"]), (None, 2))
        self.assertEqual(d["total"]["target"], 651000)
        self.assertEqual([c["name"] for c in targets.build(JAN, today=date(2027, 1, 3), only={self.b.id})["clients"]], ["Beta"])
        self.assertEqual(targets.build(JAN, today=date(2027, 1, 3), platform="swiggy")["total"]["target"], 310000)
        self.assertEqual(targets.build(JAN, today=date(2026, 12, 24))["elapsed"], 0)  # uploaded before the month begins

    def test_the_weekday_pattern_comes_from_the_weeks_before_the_month(self):
        for i in range(1, 57):
            d = JAN - timedelta(i)
            self.sold(self.a, "zomato", d, 2000 if d.weekday() == 5 else 1000)
        self.sold(self.a, "zomato", JAN, 99999)  # the month's own days never move its targets
        self.upload(("Zomato", "111", "Jan 2027", 310000), ("Zomato", "333", "Jan 2027", 31000))
        d = targets.build(JAN, today=date(2027, 1, 5))
        for c in d["clients"]:  # Beta has no history: the shared pattern
            self.assertAlmostEqual(c["days"][1][0] / c["days"][3][0], 2, places=2)

    def test_one_target_for_both_apps(self):
        SalesTarget.objects.create(outlet=self.a, month=JAN, amount=310000)
        for d in range(1, 11):
            if d != 2:  # an old gap of one app is just missing
                self.sold(self.a, "zomato", date(2027, 1, d), 6000)
            if d < 10:  # Swiggy's last day is late: that day waits for it
                self.sold(self.a, "swiggy", date(2027, 1, d), 4000)
        d = targets.build(JAN, today=date(2027, 1, 11))
        a = d["clients"][0]
        self.assertEqual((a["target"], a["sold"], a["due"], a["missing"], a["last_sold"]), (310000, 84000, 90000, 2, None))
        self.assertEqual((a["pct"], d["no_target"], len(a["outlets"])), (93.3, 0, 1))

    def test_an_app_an_outlet_is_not_on_is_not_waited_for(self):
        SalesTarget.objects.create(outlet=self.a, month=JAN, amount=310000)
        self.sold(self.a, "swiggy", date(2026, 11, 20), 500)  # stopped there long ago
        for d in (1, 2):
            self.sold(self.a, "zomato", date(2027, 1, d), 10000)
        a = targets.build(JAN, today=date(2027, 1, 3))["clients"][0]
        self.assertEqual((a["sold"], a["pct"], a["missing"]), (20000, 100, 0))
        self.sold(self.a, "swiggy", date(2026, 12, 30), 500)  # still sells there: its January is only late
        a = targets.build(JAN, today=date(2027, 1, 3))["clients"][0]
        self.assertEqual((a["sold"], a["missing"]), (None, 2))

    def test_an_outlet_has_one_kind_of_target(self):
        SalesTarget.objects.create(outlet=self.a, month=JAN, amount=5)
        self.upload(("Zomato", "111", "Jan 2027", 700))
        self.assertEqual(self.saved(), {("A", "zomato"): 700})
        targets.store({(self.a.id, None, JAN): 900})
        self.assertEqual(self.saved(), {("A", None): 900})
        self.assertEqual((targets.store({(self.a.id, None, JAN): 0})["removed"], self.saved()), (1, {}))

    def test_team_filter_and_staff_only(self):
        self.upload(("Zomato", "111", "Jan 2027", 1000), ("Zomato", "333", "Jan 2027", 1000))
        with mock.patch("django.utils.timezone.localdate", return_value=date(2027, 1, 5)):
            r = self.api.get("/api/staff/targets?team=team_a").json()
        self.assertEqual((r["month"], [c["name"] for c in r["clients"]]), ("2027-01", ["Alpha"]))
        self.assertEqual(self.api.get("/api/staff/targets?month=junk").status_code, 400)
        self.api.force_authenticate(self.plain)
        self.assertEqual([self.api.get("/api/staff/targets").status_code, self.api.post("/api/staff/targets").status_code, self.api.get("/api/staff/targets/sheet").status_code], [403] * 3)
