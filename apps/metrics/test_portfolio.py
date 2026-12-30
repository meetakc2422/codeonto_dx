from datetime import date, timedelta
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
        cls.kpi = {k.code: k for k in Kpi.objects.filter(code__in=["gross_revenue", "net_revenue", "discount_given", "delivered_orders", "ad_spend", "ad_sales", "online_pct"])}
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
        self.assertEqual(self.at(s, "Alpha Foods", "net_sales", "2026-12-16"), 1000 + 500)    # Zomato Sales (already after its discount) plus Swiggy net
        self.assertEqual(self.at(s, "Alpha Foods", "gross_sales", "2026-12-16"), 1100 + 550)  # each app's sales plus its discount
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
        self.assertEqual(self.at(z, "Alpha Foods", "net_sales", "2026-12-16"), 1000)
        self.assertEqual(self.at(z, "Alpha Foods", "gross_sales", "2026-12-16"), 1100)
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
        self.assertEqual((z["series"]["net_sales"][i], sw["series"]["net_sales"][i]), (1000, 500))
        self.assertEqual(alpha["series"]["net_sales"][i], 1500)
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
        self.assertEqual(len(wb.sheetnames), 10)
        plain, gst = [[row[7] for row in wb[n].iter_rows(min_row=2, values_only=True)] for n in ("Ad spend", "Ad spend with 18% GST")]
        self.assertEqual([None if v is None else round(v * 1.18, 2) for v in plain], [None if v is None else round(v, 2) for v in gst])
        rows = list(wb["Net sales"].iter_rows(values_only=True))
        self.assertEqual(rows[0][:7], ("Client", "Brand", "City", "Subzone", "Outlet", "Zomato ID", "Swiggy ID"))
        self.assertEqual(rows[0][7:10], ("Wed, 16 Dec (the day) · Total", "Wed, 16 Dec (the day) · Zomato", "Wed, 16 Dec (the day) · Swiggy"))  # side by side
        body = {(x[0], x[4]): x for x in rows[1:]}
        tot, zom, swi = 7, 8, 9           # the day: Total, Zomato, Swiggy
        w_tot, w_zom, w_swi = 22, 23, 24  # week so far
        self.assertEqual(rows[1][0], "All clients (1)")  # Beta Cafe has only a November figure
        everything = body[("Alpha Foods", "All outlets")]
        self.assertEqual((everything[tot], everything[zom], everything[swi]), (1500, 1000, 500))  # Zomato Sales 1000 (after its discount), Swiggy net 500
        self.assertEqual((everything[w_tot], everything[w_zom], everything[w_swi]), (1800, 1000, 800))  # the 15th's Swiggy 300 and the 16th
        z, s = body[("Alpha Foods", "Z outlet")], body[("Alpha Foods", "S outlet")]
        self.assertEqual((z[tot], z[zom], z[swi]), (1000, 1000, None))      # a Zomato-only outlet has nothing under Swiggy
        self.assertEqual((s[tot], s[zom], s[swi]), (500, None, 500))
        self.assertEqual(z[1:4], ("A1", "Delhi", None))                   # brand, city, subzone (none set)
        self.assertEqual(len([k for k in body if k[0] == "Alpha Foods"]), 3)  # the client row and one row for each outlet, not one for each platform
        self.assertNotIn("Demo Co", {k[0] for k in body})
        # a ratio sheet is a ratio, not a sum
        roas = {(x[0], x[4]): x for x in wb["Ad return"].iter_rows(min_row=2, values_only=True)}
        row = roas[("Alpha Foods", "All outlets")]
        self.assertAlmostEqual(row[tot], 5.0)
        self.assertAlmostEqual(row[zom], 5.0)
        self.assertIsNone(row[swi])  # Swiggy ran no ads

    def test_excel_with_one_platform_has_just_one_column_per_figure(self):
        import io

        from openpyxl import load_workbook

        c = APIClient()
        c.force_authenticate(self.user)
        wb = load_workbook(io.BytesIO(c.get("/api/staff/portfolio/xlsx", {"month": "2026-12", "date": "2026-12-16", "platform": "swiggy"}).content))
        head = list(wb["Net sales"].iter_rows(max_row=1, values_only=True))[0]
        self.assertEqual(head[7], "Wed, 16 Dec (the day)")
        self.assertFalse(any("·" in h for h in head if h))

    def test_excel_for_a_date_range_spanning_two_months(self):
        import io

        from openpyxl import load_workbook

        c = APIClient()
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio/xlsx", {"from": "2026-11-30", "to": "2026-12-16"})
        self.assertEqual(r.status_code, 200)
        wb = load_workbook(io.BytesIO(r.content))
        head = list(wb["Net sales"].iter_rows(max_row=1, values_only=True))[0]
        # 15 figures, then a total and a change for each of the 3 weeks from Monday 30 Nov, then the range's own total and average, then its days
        self.assertEqual([h.split(" · ")[0] for h in head[52:70:3]], ["Week 30 Nov - 6 Dec", "Change vs week before", "Week 7 Dec - 13 Dec", "Change vs week before",
                                                                    "Week 14 Dec - 16 Dec", "Change vs same days, week before"])
        self.assertEqual(head[70:76:3], ("Range total · Total", "Range avg per day · Total"))
        self.assertEqual(head[76], "Mon, 30 Nov · Total")     # the first day column is the first day picked
        self.assertEqual(head[-1], "Wed, 16 Dec · Swiggy")    # and the last is the date compared on
        self.assertEqual(len(head), 7 + 3 * (15 + 6 + 2 + 17))
        rows = {(x[0], x[4]): x for x in wb["Net sales"].iter_rows(min_row=2, values_only=True)}
        everything = rows[("Alpha Foods", "All outlets")]
        self.assertEqual(everything[70], 1000 + 500 + 300)    # 15 Dec Swiggy 300, 16 Dec Zomato 1000 + Swiggy 500
        self.assertEqual(everything[73], 1800 / 2)            # over the two days that had figures
        self.assertEqual((everything[52], everything[64], everything[67]), (None, 1800, None))  # its first week has no figures; nothing before to compare the third with
        self.assertEqual(rows[("Beta Cafe", "All outlets")][70], 200)  # its 30 Nov figure is inside the range, so it is listed

    def test_every_week_of_the_month_against_the_week_before(self):
        import io

        from openpyxl import load_workbook

        for i in range(24):  # Monday 23 Nov to Wednesday 16 Dec: 100 a day, 200 from 7 Dec
            day = date(2026, 11, 23) + timedelta(days=i)
            self.put(self.d, "swiggy", day, net_revenue=100 if day < date(2026, 12, 7) else 200)
        Client.objects.filter(pk=self.demo.pk).update(is_demo=False)
        c = APIClient()
        c.force_authenticate(self.user)
        wb = load_workbook(io.BytesIO(c.get("/api/staff/portfolio/xlsx", {"month": "2026-12", "date": "2026-12-10", "platform": "swiggy"}).content))
        rows = list(wb["Net sales"].iter_rows(values_only=True))
        at = rows[0].index("Week 30 Nov - 6 Dec")
        row = next(r for r in rows if r[0] == "Demo Co" and r[4] == "All outlets")
        self.assertEqual(row[at:at + 6], (700, 0, 1400, 1, 600, 0))  # the day picked (10 Dec) does not cut the month short
        self.assertEqual(rows[0][at + 4:at + 6], ("Week 14 Dec - 16 Dec", "Change vs same days, week before"))
        d = self.sheet()
        last = lambda today: d["days"][portfolio.weeks_of(d, today=today)[-1][1]]
        self.assertEqual((last(date(2026, 12, 17)), last(date(2026, 12, 16))), ("2026-12-16", "2026-12-15"))  # today is not over: left out
        ws = wb["Net sales"]
        self.assertEqual([ws.cell(row=2, column=at + 1 + i).number_format for i in range(2)], ["#,##0", "+0%;-0%;0%"])

    def test_week_on_week_and_month_on_month_compare_the_same_days(self):
        # Wed 16 Dec: Mon-Wed against Mon-Wed last week, 1-16 Dec against 1-16 Nov
        days = portfolio.month_days(date(2026, 11, 1)) + portfolio.month_days(date(2026, 12, 1))
        days = [d.isoformat() for d in days]
        at = days.index
        r, week, month = at("2026-12-16"), at("2026-12-14"), at("2026-12-01")
        sales = [100 if d < "2026-12-01" else 150 if d < "2026-12-14" else 300 for d in days]
        run = lambda: portfolio.figures({"orders": sales}, days, "orders", None, "count", r, week, month)
        self.assertEqual(run()[5:8], [900, 450, 1.0])
        self.assertEqual(run()[8:11], [13 * 150 + 900, 1600, (2850 - 1600) / 1600])
        sales[at("2026-11-05")] = None  # one day of sixteen: still fair
        self.assertAlmostEqual(run()[10], (2850 - 1500) / 1500)
        # 8 Dec is missing too: one day of three is not fair for the week; the months now miss one and three days of sixteen, not fair either
        sales[at("2026-12-08")] = sales[at("2026-11-06")] = sales[at("2026-11-07")] = None
        self.assertEqual((run()[6], run()[7], run()[10]), (300, None, None))

    def test_excel_range_needs_both_dates_in_order(self):
        c = APIClient()
        c.force_authenticate(self.user)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx", {"from": "2026-12-01"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx", {"from": "2026-12-10", "to": "2026-12-01"}).status_code, 400)
        self.assertEqual(c.get("/api/staff/portfolio/xlsx", {"from": "2025-01-01", "to": "2026-12-16"}).status_code, 400)

    def test_page_can_ask_for_zomato_and_swiggy_apart(self):
        c = APIClient()
        c.force_authenticate(self.user)
        plain = c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16"}).json()
        self.assertNotIn("platforms", plain["clients"][0])  # the usual page stays light
        d = c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16", "split": "1"}).json()
        alpha = next(x for x in d["clients"] if x["name"] == "Alpha Foods")
        i = d["days"].index("2026-12-16")
        self.assertEqual((alpha["platforms"]["zomato"]["net_sales"][i], alpha["platforms"]["swiggy"]["net_sales"][i]), (1000, 500))
        self.assertEqual(alpha["series"]["net_sales"][i], 1500)
        self.assertEqual(alpha["outlets"][0]["platforms"]["zomato"]["orders"][i], 10)

    def test_the_last_day_an_apps_late_figures_are_in(self):
        from apps.metrics.portfolio import _in_till
        got = _in_till({("swiggy", "ad_spend"): [10, 12, 11, 1, 0], ("zomato", "ad_spend"): [30, 31, 30, 29, 30]})
        self.assertEqual((got["swiggy"]["ad_spend"], got["zomato"]["ad_spend"], got["swiggy"]["discounts"]), (2, 4, -1))  # one outlet's early figure is not the day
        c = APIClient()
        c.force_authenticate(self.user)
        self.assertEqual(set(c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16", "split": "1"}).json()["in_till"]), {"zomato", "swiggy"})

    def test_side_by_side_has_the_stretch_before_a_picked_range(self):
        first, last = date(2026, 10, 10), date(2026, 12, 16)
        d = portfolio.build(date(2026, 12, 1), last, today=TODAY, split=True, start=first)
        self.assertEqual((d["range_from"], d["days"][d["range_from"]]), ((last - first).days + 1, "2026-10-10"))
        self.assertEqual(portfolio.build(date(2026, 12, 1), last, today=TODAY, start=first)["days"][0], "2026-10-10")

    def test_split_page_carries_online_percentages_as_sums_and_counts(self):
        day = date(2026, 12, 16)
        self.put(self.z, "zomato", day, online_pct=96)
        self.put(self.s, "swiggy", day, online_pct=90)
        c = APIClient()
        c.force_authenticate(self.user)
        d = c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16", "split": "1"}).json()
        alpha = next(x for x in d["clients"] if x["name"] == "Alpha Foods")
        i = d["days"].index("2026-12-16")
        on = alpha["online"]
        self.assertEqual((on["zomato"]["s"][i], on["zomato"]["n"][i]), (96, 1))
        self.assertEqual((on["swiggy"]["s"][i], on["swiggy"]["n"][i]), (90, 1))
        self.assertEqual((on["total"]["s"][i], on["total"]["n"][i]), (186, 2))   # an average is sum over count, so clients add up exactly
        z_outlet = next(o for o in alpha["outlets"] if o["name"].startswith("A1"))
        self.assertEqual((z_outlet["online"]["zomato"]["n"][i], z_outlet["online"]["swiggy"]["n"][i]), (1, 0))
        self.assertEqual(alpha["online"]["total"]["n"][d["days"].index("2026-12-15")], 0)  # no figure that day
        plain = c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16"}).json()
        self.assertNotIn("online", plain["clients"][0])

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


    def get(self, **params):
        c = APIClient()
        c.force_authenticate(self.user)
        return c.get("/api/staff/portfolio", {"month": "2026-12", "date": "2026-12-16", **params})

    def test_no_filter_lists_everything_and_the_picker_options(self):
        body = self.get().json()
        self.assertFalse(body["filtered"])
        self.assertEqual({c["name"] for c in body["options"]}, {"Alpha Foods", "Beta Cafe"})  # the demo client is not offered
        alpha = next(c for c in body["options"] if c["name"] == "Alpha Foods")
        self.assertEqual({b["name"] for b in alpha["brands"]}, {"A1", "A2"})

    def test_picking_a_brand_keeps_only_its_outlets(self):
        body = self.get(brands=str(self.z.brand_id)).json()
        self.assertTrue(body["filtered"])
        client = next(c for c in body["clients"] if c["name"] == "Alpha Foods")
        self.assertEqual([o["id"] for o in client["outlets"]], [self.z.id])
        self.assertEqual(client["series"]["orders"][body["days"].index("2026-12-16")], 10)   # Swiggy's 5 are left out
        self.assertEqual([c["name"] for c in body["clients"]], ["Alpha Foods"])                # Beta has nothing picked

    def test_brands_and_outlets_add_together(self):
        body = self.get(brands=str(self.z.brand_id), outlets=str(self.s.id)).json()
        client = next(c for c in body["clients"] if c["name"] == "Alpha Foods")
        self.assertEqual(client["series"]["orders"][body["days"].index("2026-12-16")], 15)

    def test_a_team_keeps_only_its_clients_also_out_of_the_picked_ones(self):
        Client.objects.filter(pk=self.client_a.pk).update(team="team_a")
        self.put(self.b, "zomato", date(2026, 12, 16), gross_revenue=70, delivered_orders=1)
        api = APIClient()
        api.force_authenticate(self.user)
        get = lambda q: api.get("/api/staff/portfolio?date=2026-12-16&" + q)
        names = lambda q: [c["name"] for c in get(q).json()["clients"]]
        self.assertEqual(names(""), ["Alpha Foods", "Beta Cafe"])
        self.assertEqual(names("team=team_a"), ["Alpha Foods"])
        self.assertEqual(names("team=team_b"), [])
        self.assertEqual(names("team=none"), ["Beta Cafe"])
        self.assertEqual(names(f"team=team_a&outlets={self.s.id},{self.b.id}"), ["Alpha Foods"])
        self.assertEqual(get("team=pune").status_code, 400)
        self.assertEqual({c["name"]: c["team"] for c in get("").json()["options"]}, {"Alpha Foods": "team_a", "Beta Cafe": ""})
        self.assertEqual(api.get("/api/staff/portfolio/xlsx?date=2026-12-16&team=team_a").status_code, 200)

    def test_staff_move_a_client_to_a_team(self):
        api = APIClient()
        api.force_authenticate(self.user)
        url = f"/api/staff/clients/{self.client_a.pk}"
        self.assertEqual(api.patch(url, {"team": "team_b"}, format="json").json()["team"], "team_b")
        self.assertEqual(api.patch(url, {"name": "Alpha Foods"}, format="json").json()["team"], "team_b")  # other edits leave it
        self.assertEqual(api.patch(url, {"team": "pune"}, format="json").status_code, 400)
        self.assertEqual(api.patch(url, {"team": ""}, format="json").json()["team"], "")
        api.force_authenticate(self.plain)
        self.assertEqual(api.patch(url, {"team": "team_a"}, format="json").status_code, 403)

    def test_a_bad_list_is_refused_and_the_excel_follows_the_pick(self):
        self.assertEqual(self.get(outlets="x").status_code, 400)
        c = APIClient()
        c.force_authenticate(self.user)
        r = c.get("/api/staff/portfolio/xlsx", {"month": "2026-12", "date": "2026-12-16", "outlets": str(self.s.id)})
        self.assertEqual(r.status_code, 200)
        from io import BytesIO
        from openpyxl import load_workbook
        ws = load_workbook(BytesIO(r.content))["Orders"]
        names = [row[0].value for row in ws.iter_rows(min_row=2)]
        self.assertIn("Alpha Foods", names)
        self.assertEqual([r[0].value for r in ws.iter_rows(min_row=2, max_row=3)], ["All clients (1)", "Alpha Foods"])
