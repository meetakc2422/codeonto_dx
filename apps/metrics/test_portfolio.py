from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi, Platform
from apps.metrics import portfolio
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client

TODAY = date(2026, 12, 19)  # a Saturday


class PortfolioTests(TestCase):
    """The client portfolio sheet: one row per client, one value per day, Zomato and Swiggy made comparable."""

    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        cls.client_a = Client.objects.create(name="Alpha Foods")
        cls.client_b = Client.objects.create(name="Beta Cafe")
        cls.demo = Client.objects.create(name="Demo Co", is_demo=True)
        cls.z = BrandOutlet.objects.create(brand=Brand.objects.create(client=cls.client_a, name="A1", industry=industry), outlet_name="Z outlet", city="Delhi")
        cls.s = BrandOutlet.objects.create(brand=Brand.objects.create(client=cls.client_a, name="A2", industry=industry), outlet_name="S outlet", city="Delhi")
        cls.b = BrandOutlet.objects.create(brand=Brand.objects.create(client=cls.client_b, name="B1", industry=industry), outlet_name="B outlet", city="Pune")
        cls.d = BrandOutlet.objects.create(brand=Brand.objects.create(client=cls.demo, name="D1", industry=industry), outlet_name="D outlet", city="Pune")
        cls.kpi = {k.code: k for k in Kpi.objects.filter(code__in=["gross_revenue", "net_revenue", "discount_given", "delivered_orders", "ad_spend", "ad_sales"])}
        cls.plat = {p.code: p for p in Platform.objects.filter(code__in=["zomato", "swiggy", "district"])}
        day = date(2026, 12, 16)
        # Zomato: sales 1000, discount 100, 10 orders, ads 80 for 400.  Swiggy: net sales 500, discount 50, 5 orders
        cls.put(cls.z, "zomato", day, gross_revenue=1000, discount_given=100, delivered_orders=10, ad_spend=80, ad_sales=400)
        cls.put(cls.s, "swiggy", day, net_revenue=500, discount_given=50, delivered_orders=5)
        cls.put(cls.s, "swiggy", date(2026, 12, 15), net_revenue=300, delivered_orders=3)
        cls.put(cls.b, "zomato", date(2026, 11, 30), gross_revenue=200, delivered_orders=2)
        cls.put(cls.b, "district", day, gross_revenue=9999, delivered_orders=99)  # dining: left out
        cls.put(cls.d, "zomato", day, gross_revenue=7777, delivered_orders=7)      # a demo client: left out
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)
        cls.plain = get_user_model().objects.create_user("client", password="x")

    @classmethod
    def put(cls, outlet, platform, day, **kpis):
        for code, value in kpis.items():
            MetricDaily.objects.create(outlet=outlet, platform=cls.plat[platform], kpi=cls.kpi[code], metric_date=day, value=Decimal(value))

    def sheet(self, month=date(2026, 12, 1), ref=date(2026, 12, 16)):
        return portfolio.build(month, ref, today=TODAY)

    def row(self, sheet, name):
        return next(c for c in sheet["clients"] if c["name"] == name)

    def at(self, sheet, name, metric, day):
        return self.row(sheet, name)["series"][metric][sheet["days"].index(day)]

    def test_net_and_gross_sales_put_both_platforms_on_the_same_footing(self):
        s = self.sheet()
        self.assertEqual(self.at(s, "Alpha Foods", "net_sales", "2026-12-16"), 900 + 500)     # Zomato sales - discount, Swiggy net
        self.assertEqual(self.at(s, "Alpha Foods", "gross_sales", "2026-12-16"), 1000 + 550)  # Zomato sales, Swiggy net + discount
        self.assertEqual(self.at(s, "Alpha Foods", "orders", "2026-12-16"), 15)
        self.assertEqual(self.at(s, "Alpha Foods", "ad_spend", "2026-12-16"), 80)
        self.assertEqual(self.at(s, "Alpha Foods", "ad_sales", "2026-12-16"), 400)
        self.assertEqual(self.at(s, "Alpha Foods", "discounts", "2026-12-16"), 100 + 50)

    def test_a_day_without_figures_is_null_not_zero(self):
        s = self.sheet()
        self.assertIsNone(self.at(s, "Alpha Foods", "net_sales", "2026-12-17"))
        self.assertEqual(self.at(s, "Alpha Foods", "net_sales", "2026-12-15"), 300)  # Swiggy only that day
        self.assertIsNone(self.at(s, "Alpha Foods", "ad_spend", "2026-12-15"))

    def test_dining_and_demo_clients_are_left_out(self):
        s = self.sheet()
        self.assertEqual({c["name"] for c in s["clients"]}, {"Alpha Foods"})  # Beta has only November + dining; Demo is demo
        s = self.sheet(month=date(2026, 11, 1), ref=date(2026, 11, 30))
        self.assertEqual({c["name"] for c in s["clients"]}, {"Beta Cafe"})
        self.assertEqual(self.at(s, "Beta Cafe", "gross_sales", "2026-11-30"), 200)

    def test_the_days_cover_the_week_when_it_starts_in_the_month_before(self):
        # 2 Dec 2026 is a Wednesday: its week started on Monday 30 Nov
        s = self.sheet(ref=date(2026, 12, 2))
        self.assertEqual(s["days"][0], "2026-11-01")  # the month before is loaded whole, for the last-week and last-month comparisons
        self.assertEqual(s["month_from"], 30)
        self.assertEqual(s["week_from"], 29)
        self.assertEqual(s["days"][s["ref_index"]], "2026-12-02")

    def test_the_sheet_stops_at_today(self):
        self.assertEqual(self.sheet()["days"][-1], "2026-12-19")

    def test_one_platform_alone(self):
        z = portfolio.build(date(2026, 12, 1), date(2026, 12, 16), today=TODAY, platform="zomato")
        self.assertEqual(self.at(z, "Alpha Foods", "net_sales", "2026-12-16"), 900)
        self.assertEqual(self.at(z, "Alpha Foods", "gross_sales", "2026-12-16"), 1000)
        self.assertEqual(self.at(z, "Alpha Foods", "orders", "2026-12-16"), 10)
        s = portfolio.build(date(2026, 12, 1), date(2026, 12, 16), today=TODAY, platform="swiggy")
        self.assertEqual(self.at(s, "Alpha Foods", "net_sales", "2026-12-16"), 500)
        self.assertEqual(self.at(s, "Alpha Foods", "gross_sales", "2026-12-16"), 550)
        self.assertIsNone(self.at(s, "Alpha Foods", "ad_spend", "2026-12-16"))  # the ads were Zomato's
        self.assertEqual(s["platform"], "swiggy")

    def test_an_unknown_platform_is_refused(self):
        c = APIClient()
        c.force_authenticate(self.user)
        self.assertEqual(c.get("/api/staff/portfolio", {"platform": "district"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio", {"platform": "swiggy"}).status_code, 200)

    def test_only_staff_can_open_it(self):
        c = APIClient()
        c.force_authenticate(self.plain)
        self.assertEqual(c.get("/api/staff/portfolio").status_code, 403)
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["metrics"], portfolio.METRICS)

    def test_a_future_month_or_a_date_outside_the_month_is_refused(self):
        c = APIClient()
        c.force_authenticate(self.user)
        self.assertEqual(c.get("/api/staff/portfolio", {"month": "2099-01"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-11-30"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio", {"month": "december"}).status_code, 400)

    def test_each_client_lists_its_outlets_and_they_add_up_to_the_client(self):
        s = self.sheet()
        alpha = self.row(s, "Alpha Foods")
        self.assertEqual([o["name"] for o in alpha["outlets"]], ["A1 · Z outlet", "A2 · S outlet"])
        i = s["days"].index("2026-12-16")
        z, sw = alpha["outlets"]
        self.assertEqual((z["series"]["net_sales"][i], sw["series"]["net_sales"][i]), (900, 500))
        self.assertEqual(alpha["series"]["net_sales"][i], 1400)
        self.assertIsNone(z["series"]["net_sales"][s["days"].index("2026-12-15")])  # the Zomato outlet has no figure that day, only Swiggy
        self.assertEqual(alpha["series"]["net_sales"][s["days"].index("2026-12-15")], 300)

    def test_excel_has_a_sheet_per_figure_with_client_and_outlet_rows(self):
        import io

        from openpyxl import load_workbook

        c = APIClient()
        c.force_authenticate(self.plain)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx").status_code, 403)
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio/xlsx", {"month": "2026-12", "date": "2026-12-16"})
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.sheetnames[:3], ["Net sales", "Gross sales", "Orders"])
        self.assertEqual(len(wb.sheetnames), 9)
        rows = [x for x in wb["Net sales"].iter_rows(min_row=3, values_only=True) if x[7] is not None or x[0] == "Client"]  # without each block's name band
        self.assertEqual(rows[0][:8], ("Client", "Brand", "City", "Subzone", "Outlet", "Zomato ID", "Swiggy ID", "Platform"))
        body = {(x[0], x[4], x[7]): x for x in rows[1:]}
        day, wtd = 8, 13
        self.assertEqual(body[("Alpha Foods", "All outlets", "Total")][day], 1400)
        self.assertEqual(body[("Alpha Foods", "All outlets", "Zomato")][day], 900)   # Zomato sales 1000 less its 100 discount
        self.assertEqual(body[("Alpha Foods", "All outlets", "Swiggy")][day], 500)
        self.assertEqual(body[("Alpha Foods", "Z outlet", "Total")][day], 900)
        self.assertEqual(body[("Alpha Foods", "Z outlet", "Total")][1:4], ("A1", "Delhi", None))  # brand, city, subzone (none set)
        self.assertEqual(body[("Alpha Foods", "Z outlet", "Swiggy")][day] if ("Alpha Foods", "Z outlet", "Swiggy") in body else None, None)
        self.assertEqual(body[("Alpha Foods", "S outlet", "Swiggy")][day], 500)
        self.assertEqual(body[("Alpha Foods", "All outlets", "Total")][wtd], 1400 + 300)  # week so far: the 15th's 300 plus the 16th
        self.assertEqual(body[("Alpha Foods", "All outlets", "Swiggy")][wtd], 800)
        self.assertEqual(body[("Alpha Foods", "All outlets", "Zomato")][wtd], 900)
        self.assertNotIn("Demo Co", {k[0] for k in body})
        self.assertEqual(rows[1][0], "All clients (1)")  # Beta Cafe has only a November figure
        # a ratio sheet is a ratio, not a sum
        roas = {(x[0], x[4], x[7]): x for x in wb["Ad return"].iter_rows(min_row=4, values_only=True) if x[7]}
        band = [x[0] for x in wb["Ad return"].iter_rows(min_row=4, max_row=4, values_only=True)]
        self.assertEqual(band, ["Ad return"])  # each block starts with the data point's name
        self.assertAlmostEqual(roas[("Alpha Foods", "All outlets", "Total")][8], 5.0)
        self.assertAlmostEqual(roas[("Alpha Foods", "All outlets", "Zomato")][8], 5.0)
        self.assertIsNone(roas[("Alpha Foods", "All outlets", "Swiggy")][8])  # Swiggy ran no ads

    def test_excel_with_one_platform_has_only_total_rows(self):
        import io

        from openpyxl import load_workbook

        c = APIClient()
        c.force_authenticate(self.user)
        wb = load_workbook(io.BytesIO(c.get("/api/staff/portfolio/xlsx", {"month": "2026-12", "date": "2026-12-16", "platform": "swiggy"}).content))
        self.assertEqual({x[7] for x in wb["Net sales"].iter_rows(min_row=4, values_only=True)} - {None}, {"Total"})

    def test_excel_for_a_date_range_spanning_two_months(self):
        import io

        from openpyxl import load_workbook

        c = APIClient()
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio/xlsx", {"from": "2026-11-30", "to": "2026-12-16"})
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.content))
        head = list(wb["Net sales"].iter_rows(min_row=3, max_row=3, values_only=True))[0]
        self.assertEqual(head[19:21], ("Range total", "Range avg per day"))
        self.assertEqual(head[21], "Mon, 30 Nov")          # the first day column is the first day picked
        self.assertEqual(head[-1], "Wed, 16 Dec")         # and the last is the date compared on
        self.assertEqual(len(head), 21 + 17)
        rows = {(x[0], x[4], x[7]): x for x in wb["Net sales"].iter_rows(min_row=4, values_only=True) if x[7]}
        total = rows[("Alpha Foods", "All outlets", "Total")]
        self.assertEqual(total[19], 900 + 500 + 300)     # 15 Dec Swiggy 300, 16 Dec Zomato 900 + Swiggy 500
        self.assertEqual(total[20], 1700 / 2)            # over the two days that had figures
        self.assertIn(("Beta Cafe", "All outlets", "Total"), rows)  # its 30 Nov figure is inside the range, so it is listed
        self.assertEqual(rows[("Beta Cafe", "All outlets", "Total")][19], 200)

    def test_excel_range_needs_both_dates_in_order(self):
        c = APIClient()
        c.force_authenticate(self.user)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx", {"from": "2026-12-01"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx", {"from": "2026-12-10", "to": "2026-12-01"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx", {"from": "2025-01-01", "to": "2026-12-16"}).status_code, 400)

    def test_page_data_for_a_date_range(self):
        c = APIClient()
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio", {"from": "2026-11-30", "to": "2026-12-16"})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["days"][d["range_from"]], "2026-11-30")   # where the picked days begin
        self.assertEqual(d["days"][d["ref_index"]], "2026-12-16")    # and end: the day the comparisons are made on
        self.assertIn("Beta Cafe", [x["name"] for x in d["clients"]])  # its 30 Nov figure is inside the range
        plain = c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16"}).json()
        self.assertIsNone(plain["range_from"])
        self.assertEqual(c.get("/api/staff/portfolio", {"from": "2026-12-01"}).status_code, 400)
