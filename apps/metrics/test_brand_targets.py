"""One net sales target per brand and month (brand_targets.py)."""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi, Platform
from apps.metrics import brand_targets as bt
from apps.metrics.models import BrandSheetName, BrandTarget, MetricDaily, SalesTarget
from apps.outlets.models import Brand, BrandOutlet, Client

DEC, TODAY = date(2026, 12, 1), date(2026, 12, 28)


class Figures(SimpleTestCase):
    """The first rows of the team's own December sheet, over the 31 days December has."""

    def row(self, target, z, s, last_z, last_s, last_days=30):
        a = lambda v, d, n: {"sold": v, "days": d, "avg": None if v is None else v / n}
        return bt.figures(target, {"zomato": a(z, 27, 27), "swiggy": a(s, 27, 27)}, {"zomato": a(last_z, last_days, 30), "swiggy": a(last_s, last_days, 30)}, 31, 27, 30, True)

    def test_the_teams_sheet(self):
        r = self.row(300000, 258496, 28643, 178262, 66349)  # Alba Patisserie
        self.assertEqual((r["last"]["total"], r["growth"], r["now"]["total"]), (244611, 22.64, 287139))
        self.assertEqual((round(r["need"]), round(r["avg"]), r["pace"], r["reached"]), (9677, 10635, 9.89, 95.7))
        self.assertEqual(round(r["need_now"]), round((300000 - 287139) / 4))
        r = self.row(10000000, 5784718, 1863258, 7468412, 2622015)
        self.assertEqual((r["growth"], r["pace"]), (-0.9, -12.19))

    def test_a_target_already_reached_and_a_new_brand(self):
        self.assertEqual(self.row(300000, 331891, 17056, 246912, 14252)["need_now"], 0)
        r = self.row(100000, 99437, 356, None, None, 0)
        self.assertEqual((r["last"]["total"], r["growth"]), (None, None))
        self.assertIsNone(self.row(100000, 1, 1, 50000, 0, last_days=20)["growth"])  # a third of the month before is missing

    def test_late_days_are_not_bad_days(self):
        d = lambda n: DEC + timedelta(days=n - 1)
        end = d(27)
        self.assertEqual(bt._app({d(i): 100 for i in range(1, 26)}, DEC, end)["avg"], 100)      # two days late
        self.assertEqual(bt._app({d(i): 270 for i in range(1, 11)}, DEC, end)["avg"], 100)      # stopped on the 10th: the days count
        self.assertEqual(bt._app({d(i): 100 for i in range(1, 28) if i != 5}, DEC, end)["avg"], 2600 / 27)

    def test_names(self):
        self.assertEqual(bt.key("The Beer Mug [All Outlets]"), bt.key("the beer mug"))
        self.assertEqual(bt.key("Cake 'O' Clocks"), "cakeoclocks")


class BrandTargets(TestCase):
    @classmethod
    def setUpTestData(cls):
        industry = Industry.objects.first()
        make = lambda client, name: BrandOutlet.objects.create(brand=Brand.objects.create(client=client, name=name, industry=industry), outlet_name=f"{name} 1")
        cls.c1, cls.c2 = Client.objects.create(name="C1", team="team_a"), Client.objects.create(name="C2")
        cls.alba, cls.tandoor = make(cls.c1, "Alba Patisserie"), make(cls.c2, "Tandoor House")
        cls.twin1, cls.twin2 = make(cls.c1, "Zaika"), make(cls.c2, "Zaika")
        make(Client.objects.create(name="Demo", is_demo=True), "Demo Brand")
        kpi = {k.code: k for k in Kpi.objects.filter(code__in=["gross_revenue", "net_revenue"])}
        plat = {p.code: p for p in Platform.objects.filter(code__in=["zomato", "swiggy"])}
        rows = []
        for i in range(57):  # 1 Nov to 27 Dec
            day = date(2026, 11, 1) + timedelta(days=i)
            v = 100 if day.month == 11 else 200
            rows.append(MetricDaily(outlet=cls.alba, platform=plat["zomato"], kpi=kpi["gross_revenue"], metric_date=day, value=Decimal(v)))
            if day <= date(2026, 12, 25):
                rows.append(MetricDaily(outlet=cls.alba, platform=plat["swiggy"], kpi=kpi["net_revenue"], metric_date=day, value=Decimal(50)))
        MetricDaily.objects.bulk_create(rows)
        cls.user = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(self.user)
        p = mock.patch("django.utils.timezone.localdate", return_value=TODAY)
        p.start(); self.addCleanup(p.stop)

    def upload(self, rows, month="2026-12", head=("Brand Name", "Zomato November", "December  Target", "Actual DRR needed")):
        wb = Workbook()
        for r in [head, *rows]:
            wb.active.append(list(r))
        buf = BytesIO(); wb.save(buf)
        return self.api.post(f"/api/staff/targets/brands?month={month}", {"file": SimpleUploadedFile("t.xlsx", buf.getvalue())}, format="multipart")

    def test_the_teams_own_sheet_goes_in(self):
        r = self.upload([("Alba Patisserie [All Outlets]", 1, "3,10,000", 9), ("Tandoor", 1, 150000, 9), ("Zaika", 1, 5, 9), ("Demo Brand", 1, 5, 9), ("Maa", 1, None, 9), ("Total", 1, 99, 9)]).json()
        self.assertEqual((r["saved"], r["blank"], r["problems"]), (1, 1, []))
        self.assertEqual([(u["name"], u["guess"]) for u in r["unknown"]], [("Tandoor", self.tandoor.brand_id), ("Zaika", None), ("Demo Brand", None)])  # two brands called Zaika
        self.assertNotIn("Demo Brand", [b["name"] for b in r["brands"]])
        self.assertEqual(BrandTarget.objects.get().amount, 310000)

    def test_a_name_is_matched_once_and_remembered(self):
        row = {"name": "Tandoor", "brand_id": self.tandoor.brand_id, "amount": 150000, "month": "2026-12"}
        self.assertEqual(self.api.post("/api/staff/targets/brands/match", {"rows": [row]}, format="json").json()["saved"], 1)
        r = self.upload([("TANDOOR", 1, 160000, 9)]).json()
        self.assertEqual((r["saved"], r["unknown"]), (1, []))
        self.assertEqual(BrandTarget.objects.get(brand=self.tandoor.brand).amount, 160000)
        again = self.api.post("/api/staff/targets/brands/match", {"rows": [{**row, "name": "Ken"}]}, format="json")
        self.assertEqual(again.status_code, 400)  # the brand already has another target
        two = self.api.post("/api/staff/targets/brands/match", {"rows": [{**row, "name": "A", "month": "2027-01"}, {**row, "name": "B", "month": "2027-01"}]}, format="json")
        self.assertEqual((two.status_code, BrandSheetName.objects.count()), (400, 1))

    def test_a_sheet_of_another_month_is_refused(self):
        self.assertIn("December", self.upload([("Alba Patisserie", 1, 5, 9)], month="2027-01").json()["detail"])
        self.assertEqual(BrandTarget.objects.count(), 0)

    def test_the_month(self):
        BrandTarget.objects.create(brand=self.alba.brand, month=DEC, amount=9300)
        d = self.api.get("/api/staff/targets/brands?month=2026-12").json()
        r = next(x for x in d["rows"] if x["name"] == "Alba Patisserie")
        self.assertEqual(r["last"], {"zomato": 3000, "swiggy": 1500, "total": 4500, "days": 30})
        self.assertEqual((r["now"], r["avg"], r["need"], r["pace"]), ({"zomato": 5400, "swiggy": 1250, "total": 6650}, 250, 300, -16.67))
        self.assertEqual((r["growth"], r["missing"], r["need_now"]), (106.67, 2, 662.5))
        self.assertEqual((d["total"]["pace"], d["elapsed"], d["till"], len(d["rows"])), (-16.67, 27, "2026-12-27", 4))
        self.assertEqual(len(self.api.get("/api/staff/targets/brands?month=2026-12&team=team_a").json()["rows"]), 2)
        jan = self.api.get("/api/staff/targets/brands?month=2027-01").json()
        self.assertEqual((jan["elapsed"], jan["total"], jan["last_over"]), (0, None, False))

    def test_the_excel_goes_back_in(self):
        BrandTarget.objects.create(brand=self.twin1.brand, month=DEC, amount=700)
        r = self.api.get("/api/staff/targets/brands/xlsx?month=2026-12")
        wb = load_workbook(BytesIO(r.content))
        ws = wb.active
        head = next(row for row in ws.iter_rows() if row[1].value == "Brand")
        find = lambda client, brand: dict(zip([c.value for c in head], next(row for row in ws.iter_rows() if (row[0].value, row[1].value) == (client, brand))))
        alba = find("C1", "Alba Patisserie")
        self.assertEqual((alba["December sales so far"].value, alba["November sales total"].value, alba["Average per day"].value), (6650, 4500, 250))
        zaika = find("C1", "Zaika")
        self.assertEqual((zaika["Net sales target"].value, zaika["Ahead or behind"].number_format, zaika["Planned growth over November"].number_format), (700, "+0.0%;-0.0%;0.0%", "+0.0%;-0.0%;0.0%"))
        together = find("C1: 1 of 2 brands with a target", None)
        self.assertEqual((together["Net sales target"].value, together["December sales so far"].value), (700, None))  # Alba has no target: its sales are not set against Zaika'
        self.assertEqual([c.value for c in wb["Outlets"][2]][:6], ["C1", "Alba Patisserie", "Alba Patisserie 1", None, 6650, 250])
        for row in ws.iter_rows(min_row=2):
            if (row[0].value, row[1].value) == ("C2", "Zaika"):
                row[3].value = 800
        buf = BytesIO(); wb.save(buf)
        r = self.api.post("/api/staff/targets/brands?month=2027-01", {"file": SimpleUploadedFile("t.xlsx", buf.getvalue())}, format="multipart").json()
        self.assertEqual((r["saved"], r["unknown"], r["problems"], r["months"]), (2, [], [], ["2026-12"]))  # the month in the row counts, and the client tells the two apart
        self.assertEqual(BrandTarget.objects.get(brand=self.twin2.brand).amount, 800)

    def test_clients_add_up_their_brands(self):
        BrandTarget.objects.create(brand=self.alba.brand, month=DEC, amount=9300)
        BrandTarget.objects.create(brand=self.twin1.brand, month=DEC, amount=3100)
        MetricDaily.objects.bulk_create([MetricDaily(outlet=self.twin1, platform=Platform.objects.get(code="zomato"), kpi=Kpi.objects.get(code="gross_revenue"), metric_date=DEC + timedelta(days=i), value=Decimal(150)) for i in range(27)])
        d = self.api.get("/api/staff/targets/brands?month=2026-12").json()
        c1, c2 = d["clients"]
        self.assertEqual((c1["name"], c1["target"], c1["now"], c1["avg"], c1["pace"], c1["status"]), ("C1", 12400, {"zomato": 9450, "swiggy": 1250, "total": 10700}, 400, 0, "on"))
        self.assertEqual((c2["target"], c2["status"], len(c2["brands"])), (None, None, 2))
        rows = {r["id"]: r for r in d["rows"]}
        self.assertEqual({rows[i]["name"]: rows[i]["status"] for i in c1["brands"]}, {"Alba Patisserie": "behind", "Zaika": "reached"})
        self.assertEqual((c1["need_now"], d["total"]["need_now"]), (662.5, 662.5))  # what Zaika sold on top does not lower what Alba needs
        o = rows[self.alba.brand_id]["outlets"]
        self.assertEqual([(x["name"], x["now"]["total"], x["last"]["total"], x["missing"]) for x in o], [("Alba Patisserie 1", 6650, 4500, 2)])

    def test_outlet_targets_inside_their_brand(self):
        SalesTarget.objects.create(outlet=self.alba, month=DEC, amount=13300)
        SalesTarget.objects.create(outlet=self.tandoor, month=DEC, amount=10)
        d = self.api.get("/api/staff/targets/brands?month=2026-12").json()
        rows = {r["name"]: r for r in d["rows"]}
        o = rows["Alba Patisserie"]["outlets"][0]
        self.assertEqual((o["target"], o["reached"], o["status"]), (13300, 50, "behind"))
        self.assertEqual((rows["Alba Patisserie"]["target"], rows["Alba Patisserie"]["from_outlets"], d["covered"]), (13300, True, 2))  # no target of its own: the outlets' added up
        self.assertEqual([(x["target"], x["now"]["total"]) for x in rows["Tandoor House"]["outlets"]], [(10, None)])
        ws = load_workbook(BytesIO(self.api.get("/api/staff/targets/brands/xlsx?month=2026-12").content))["Outlets"]
        self.assertIn(("Alba Patisserie 1", 13300, 0.5), [(r[2].value, r[11].value, r[12].value) for r in ws.iter_rows(min_row=2)])
        alba = lambda: next(r for r in self.api.get("/api/staff/targets/brands?month=2026-12").json()["rows"] if r["name"] == "Alba Patisserie")
        second = BrandOutlet.objects.create(brand=self.alba.brand, outlet_name="Second")
        sale = MetricDaily.objects.create(outlet=second, platform=Platform.objects.get(code="zomato"), kpi=Kpi.objects.get(code="gross_revenue"), metric_date=DEC, value=Decimal(0))
        self.assertEqual(alba()["target"], 13300)  # it sells nothing
        MetricDaily.objects.filter(pk=sale.pk).update(value=5)
        self.assertEqual((alba()["target"], alba()["from_outlets"]), (None, False))  # it sells and has no target: a part is not the whole
        BrandTarget.objects.create(brand=self.alba.brand, month=DEC, amount=9300)
        self.assertEqual((alba()["target"], alba()["from_outlets"]), (9300, False))  # its own always counts

    def test_status(self):
        r = lambda sold, pace, need_now: {"target": 100, "now": {"total": sold}, "pace": pace, "need_now": need_now, "reached": sold}
        self.assertEqual([bt.status(r(*x), False) for x in ((100, 5, 0), (60, 1, 9), (50, -10, 9), (40, -11, 9))], ["reached", "on", "near", "behind"])
        self.assertEqual([bt.status(r(x, 0, None), True) for x in (100, 90, 89)], ["reached", "near_miss", "missed"])

    def test_staff_only(self):
        self.api.force_authenticate(get_user_model().objects.create_user("c", password="x"))
        for path in ("brands", "brands/xlsx"):
            self.assertEqual(self.api.get(f"/api/staff/targets/{path}").status_code, 403)
