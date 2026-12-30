"""The one set Excel for targets, by brand and by outlet with a column per month (target_format.py)."""

from datetime import date, timedelta
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import BrandTarget, MetricDaily, SalesTarget
from apps.outlets.models import Brand, BrandOutlet, Client, SwiggyOutlet, ZomatoOutlet

DEC, JAN = date(2026, 12, 1), date(2027, 1, 1)


class TargetFormat(TestCase):
    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        make = lambda client, name, z=None, s=None: BrandOutlet.objects.create(
            brand=Brand.objects.create(client=client, name=name, industry=industry), outlet_name=name, area=name, zomato=z and ZomatoOutlet.objects.create(pk=z), swiggy=s and SwiggyOutlet.objects.create(pk=s))
        c = Client.objects.create(name="Alpha", team="team_a")
        cls.a, cls.b = make(c, "Zaika", "111", "222"), make(Client.objects.create(name="Beta"), "Zest", "333")
        make(Client.objects.create(name="Demo", is_demo=True), "Demo Brand", "999")
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)
        BrandTarget.objects.create(brand=cls.a.brand, month=DEC, amount=1000)
        SalesTarget.objects.create(outlet=cls.b, month=JAN, amount=77)

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.staff)
        p = mock.patch("django.utils.timezone.localdate", return_value=date(2026, 12, 29))
        p.start(); self.addCleanup(p.stop)

    def book(self, query="month=2026-12"):
        return load_workbook(BytesIO(self.api.get(f"/api/staff/targets/format?{query}").content))

    def upload(self, wb, path="/api/staff/targets/brands?month=2026-12"):
        buf = BytesIO(); wb.save(buf)
        return self.api.post(path, {"file": SimpleUploadedFile("t.xlsx", buf.getvalue())}, format="multipart").json()

    def test_what_is_in_it(self):
        wb = self.book()
        self.assertEqual(wb.sheetnames, ["By brand", "By outlet", "How to fill"])
        rows = [[c.value for c in r] for r in wb["By brand"].iter_rows()]
        self.assertEqual(rows[0], ["Client", "Brand", "Brand ID", "Shared group", "Dec 2026", "Jan 2027", "Feb 2027", "Mar 2027", "Apr 2027", "May 2027"])
        self.assertEqual([r[:6] for r in rows[1:]], [["Alpha", "Zaika", str(self.a.brand_id), None, 1000, None], ["Beta", "Zest", str(self.b.brand_id), None, None, None]])
        self.assertEqual([[c.value for c in r][4:9] for r in wb["By outlet"].iter_rows(min_row=2)], [["111", "222", str(self.a.id), None, None], ["333", None, str(self.b.id), None, 77]])
        self.assertEqual(self.book("month=2026-12&team=team_a")["By brand"].max_row, 2)

    def test_brands_and_outlets_for_many_months_go_in_on_either_page(self):
        for path in ("/api/staff/targets/brands?month=2026-12", "/api/staff/targets?month=2026-12"):
            BrandTarget.objects.all().delete(); SalesTarget.objects.all().delete()
            BrandTarget.objects.create(brand=self.a.brand, month=DEC, amount=1000)
            wb = self.book()
            wb["By brand"]["F2"], wb["By brand"]["E3"], wb["By brand"]["G3"] = "5,00,000", 300, "₹ 400"
            SalesTarget.objects.create(outlet=self.a, platform_id="swiggy", month=DEC, amount=9)  # an older target for one app: replaced
            wb["By outlet"]["H2"] = 50
            r = self.upload(wb, path)
            self.assertEqual((r["saved"], r["saved_brands"], r["saved_outlets"], r["same"], r["problems"], r["months"]), (4, 3, 1, 1, [], ["2026-12", "2027-01", "2027-02"]))
            self.assertEqual({(t.brand_id, t.month.month, int(t.amount)) for t in BrandTarget.objects.all()},
                             {(self.a.brand_id, 12, 1000), (self.a.brand_id, 1, 500000), (self.b.brand_id, 12, 300), (self.b.brand_id, 2, 400)})
            t = SalesTarget.objects.get()
            self.assertEqual((t.outlet_id, t.platform_id, t.month, t.amount), (self.a.id, None, DEC, 50))

    def test_an_empty_cell_changes_nothing_and_zero_removes(self):
        wb = self.book()
        wb["By brand"]["E2"] = None
        self.assertEqual((self.upload(wb)["saved"], BrandTarget.objects.count()), (0, 1))
        wb["By brand"]["E2"] = 0
        r = self.upload(wb)
        self.assertEqual((r["saved"], r["removed"], BrandTarget.objects.count()), (0, 1, 0))

    def test_rows_that_were_mixed_up_are_refused(self):
        wb = self.book()
        ws = wb["By brand"]
        ws["B2"], ws["B3"] = "Zest", "Zaika"  # only the names were sorted
        ws["E2"], ws["E3"] = 5, 6
        wb["By outlet"]["B2"], wb["By outlet"]["H2"] = "Zest", 9
        r = self.upload(wb)
        self.assertEqual((r["saved"], len(r["problems"])), (0, 3))
        self.assertIn("By brand, row 2: Brand ID", r["problems"][0])
        self.assertEqual(BrandTarget.objects.get().amount, 1000)

    def test_the_first_version_of_the_outlet_sheet_is_refused_with_a_reason(self):
        wb = Workbook()
        for row in (["Client", "Brand", "Outlet", "City", "App", "Res ID", "Dec 2026"], ["Alpha", "Zaika", "x", "", "Zomato", "111", 5]):
            wb.active.append(row)
        r = self.upload(wb)
        self.assertEqual((r["saved"], len(r["problems"])), (0, 1))
        self.assertIn("older format", r["problems"][0])
        wb.active["G2"] = None  # nothing filled in there: nothing to say
        self.assertEqual(self.upload(wb)["problems"], [])

    def test_what_cannot_be_used_is_named(self):
        wb = Workbook()
        ws = wb.active
        for row in (["Brand", "Brand ID", "Janury 2027", "Dec 2026", "Jan 2030"], ["Zest", None, 1, "abc", 3], ["Zest", None, None, None, None], ["Nobody", None, None, 4, None],
                    ["Demo Brand", None, None, 4, None], ["Zaika", None, None, 5, None], ["Zaika", None, None, 6, None], [None, None, None, 99, None]):
            ws.append(row)
        r = self.upload(wb)
        text = " | ".join(r["problems"])
        self.assertEqual((r["saved"], len(r["problems"])), (0, 6))
        for part in ("“Janury 2027” is not a month", "Jan 2030 is too far", "“abc” for Dec 2026", "Nobody: no brand", "Demo Brand: no brand", "there twice for Dec 2026"):
            self.assertIn(part, text)
        self.assertEqual(BrandTarget.objects.get().amount, 1000)

    def test_brands_that_share_a_target(self):
        for o, app, code, v in ((self.a, "zomato", "gross_revenue", 30), (self.b, "zomato", "gross_revenue", 20)):
            MetricDaily.objects.bulk_create([MetricDaily(outlet=o, platform_id=app, kpi=Kpi.objects.get(code=code), metric_date=DEC + timedelta(days=i), value=v) for i in range(28)])
        wb = self.book()
        wb["By brand"]["D2"], wb["By brand"]["D3"] = "Zaika + Zest", "zaika +  zest "
        r = self.upload(wb)
        self.assertEqual((r["grouped"], r["saved"], r["problems"]), (2, 0, []))
        for query in ("", "&team=team_a"):  # a filter on one of them still brings both
            d = self.api.get(f"/api/staff/targets/brands?month=2026-12{query}").json()
            (g,) = d["clients"]
            self.assertEqual((g["name"], g["shared"], g["target"], g["now"]["total"], g["avg"], g["reached"], g["status"], len(g["brands"])), ("Zaika + Zest", True, 1000, 1400, 50, 140, "reached", 2))
            self.assertEqual(([x["target"] for x in d["rows"]], d["covered"], d["total"]["target"], d["total"]["now"]["total"]), ([None, None], 2, 1000, 1400))
        x = load_workbook(BytesIO(self.api.get("/api/staff/targets/brands/xlsx?month=2026-12").content)).worksheets[0]
        self.assertIn(("Zaika + Zest: 2 brands, one shared target", 1000), [(row[0].value, row[3].value) for row in x.iter_rows()])
        self.assertEqual((self.upload(self.book())["grouped"], self.upload(self.book())["saved"]), (0, 0))
        wb = self.book()
        wb["By brand"]["D3"] = 0
        r = self.upload(wb)
        self.assertEqual((r["grouped"], len(r["problems"])), (1, 1))
        d = self.api.get("/api/staff/targets/brands?month=2026-12").json()
        self.assertEqual([(c["name"], c["target"], c["now"]["total"]) for c in d["clients"]], [("Alpha", 1000, 840), ("Beta", None, 560)])

    def test_staff_only(self):
        self.api.force_authenticate(get_user_model().objects.create_user("c", password="x"))
        self.assertEqual(self.api.get("/api/staff/targets/format").status_code, 403)
