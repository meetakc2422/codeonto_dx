"""Sharing the Menu & Discounts report: an Excel file behind a no-login link, and the short message that goes with it."""

import io
import tempfile

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils.timezone import now
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, SwiggyOutlet, ZomatoOutlet

from .models import MenuChange, MenuWatch, OutletMenu


class MenuReportShare(TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        brand = Brand.objects.create(client=Client.objects.create(name="C"), name="Tandoor", industry=Industry.objects.first())
        self.ok = BrandOutlet.objects.create(brand=brand, outlet_name="Good", area="A")
        self.bad = BrandOutlet.objects.create(brand=brand, outlet_name="Bad", area="B", zomato=ZomatoOutlet.objects.create(res_id="22870568", name="Bad"),
                                              swiggy=SwiggyOutlet.objects.create(swiggy_id="1445838", name="Bad"))
        for o in (self.ok, self.bad):
            MenuWatch.objects.create(outlet=o)
        OutletMenu.objects.create(outlet=self.ok, platform="zomato", checked_at=now(), items={"1": {"name": "Ramen", "photo": True, "desc": True}})
        OutletMenu.objects.create(outlet=self.bad, platform="zomato", checked_at=now(), items={"1": {"name": "Gyoza", "photo": False, "desc": True}})
        MenuChange.objects.create(outlet=self.bad, platform="zomato", item_id="1", dish="Gyoza", kind="price", old="200", new="250", seen_at=now())
        from datetime import date

        from apps.consult.models import ZomatoMenuScore
        from apps.masters.models import Kpi, Module, Platform
        from apps.metrics.models import MetricDaily

        ZomatoMenuScore.objects.create(outlet=self.bad, day=date.today(), score=72, area_top=85, fetched_at=now())
        kpi = Kpi.objects.filter(code="menu_score").first() or Kpi.objects.create(code="menu_score", name="Menu Score", module=Module.objects.first(), unit="percent", aggregation="weighted_avg")
        MetricDaily.objects.create(outlet=self.bad, platform_id="swiggy", kpi=kpi, metric_date=date.today(), value=55)
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("ops", password="x", is_staff=True))

    def test_share_gives_a_login_free_excel_link_and_a_summary(self):
        with override_settings(SHARED_REPORTS_DIR=self.dir):
            r = self.api.post("/api/staff/menu-report/share")
            self.assertEqual(r.status_code, 200)
            self.assertRegex(r.json()["path"], r"^/r/[A-Za-z0-9_-]{22}$")
            self.assertIn("1 of 2 outlets need attention", r.json()["text"])
            self.assertIn("• Tandoor: 1 · Zomato score 72", r.json()["text"])
            page = APIClient().get(r.json()["path"])  # no login: a page with a Download button, not the bare file
            self.assertEqual(page.status_code, 200)
            self.assertIn("text/html", page["Content-Type"])
            self.assertIn("Download Excel", page.content.decode())
            self.assertIn('href="?download=1"', page.content.decode())
            f = APIClient().get(r.json()["path"] + "?download=1")
            self.assertEqual(f.status_code, 200)
            self.assertIn("spreadsheetml", f["Content-Type"])
            self.assertIn("attachment", f["Content-Disposition"])
            wb = load_workbook(io.BytesIO(b"".join(f.streaming_content)))
        outlets = list(wb["Outlets"].values)
        self.assertEqual(outlets[0][3:8], ("Zomato res ID", "Swiggy res ID", "Zomato menu score", "Zomato: top nearby", "Zomato: no photo"))
        self.assertEqual([x[3:7] for x in outlets[1:]], [("22870568", "1445838", 72, 85), (None, None, None, None)])  # the outlet with a saved score
        self.assertEqual(outlets[1][7], 1)  # Gyoza has no photo on Zomato
        self.assertEqual(outlets[1][10], 55)  # Swiggy score from the business report
        self.assertEqual([x[2].split(" · ")[1] for x in outlets[1:]], ["Bad", "Good"])  # the one needing attention first
        self.assertEqual([x[3:5] for x in wb["Dishes to fix"].values][1:], [("22870568", "Gyoza")])
        self.assertEqual(wb.sheetnames, ["Outlets", "Dishes to fix"])
        self.assertNotIn("Swiggy: top nearby", outlets[0])

    def test_clients_cannot_share_it_and_nothing_watched_is_refused(self):
        c = APIClient()
        c.force_authenticate(get_user_model().objects.create_user("cl", password="x"))
        self.assertEqual(c.post("/api/staff/menu-report/share").status_code, 403)
        MenuWatch.objects.all().delete()
        self.assertEqual(self.api.post("/api/staff/menu-report/share").status_code, 400)


class MenuOverviewPerApp(MenuReportShare):
    def test_overview_says_when_each_app_was_read_and_how_many_were_not(self):
        self.ok.swiggy = None
        # a Swiggy listing that was never read
        from apps.outlets.models import SwiggyOutlet

        s = SwiggyOutlet.objects.create(swiggy_id="9001", name="S")
        BrandOutlet.objects.filter(pk=self.bad.pk).update(swiggy=s)
        d = self.api.get("/api/staff/menu-changes").json()
        bad = next(o for o in d["outlets"] if o["name"].endswith("Bad"))
        self.assertEqual((bad["zomato_score"]["score"], bad["zomato_score"]["top"]), (72, 85))
        one = self.api.get(f"/api/staff/menu-changes?outlet={self.bad.id}").json()
        self.assertEqual(one["apps"][0]["score"]["score"], 72)
        self.assertIsNotNone(d["by_app"]["zomato"]["checked_at"])
        self.assertIsNone(d["by_app"]["swiggy"]["checked_at"])
        self.assertEqual(d["by_app"]["swiggy"]["unread"], 1)
        self.assertEqual(d["by_app"]["zomato"]["unread"], 0)
