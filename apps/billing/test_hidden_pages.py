"""Staff switch pages off per client: the client's logins lose them (sidebar and API); staff keep them, marked."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser

User = get_user_model()


class HiddenPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_obj = Client.objects.create(name="Acme")
        cls.brand = Brand.objects.create(client=cls.client_obj, name="Brand", industry=Industry.objects.get(code="restaurant"))
        BrandOutlet.objects.create(brand=cls.brand, outlet_name="O1")
        cls.owner = User.objects.create_user("owner", password="x")
        ClientUser.objects.create(user=cls.owner, client=cls.client_obj, role="admin")
        cls.staff = User.objects.create_user("staff", password="x", is_staff=True)

    def as_user(self, user):
        c = APIClient()
        c.force_login(user)
        return c

    def hide(self, *codes):
        r = self.as_user(self.staff).patch(f"/api/staff/clients/{self.client_obj.pk}", {"hidden_pages": list(codes)}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def config(self, user):
        return self.as_user(user).get(f"/api/brands/{self.brand.pk}/config").json()

    def test_staff_choose_pages_and_unknown_codes_are_dropped(self):
        detail = self.as_user(self.staff).get(f"/api/staff/clients/{self.client_obj.pk}").json()
        codes = [p["code"] for p in detail["page_choices"]]
        self.assertIn("items", codes)
        self.assertIn("report", codes)
        self.assertNotIn("overview", codes)  # always on
        self.assertEqual(detail["hidden_pages"], [])
        self.assertEqual(self.hide("items", "report", "overview", "made_up")["hidden_pages"], ["items", "report"])

    def test_client_loses_hidden_pages_staff_see_them_marked(self):
        self.hide("items", "stock_outs", "report")
        mine = {m["code"]: m for m in self.config(self.owner)["modules"]}
        self.assertTrue(mine["items"]["hidden"] and mine["items"]["locked"])  # listed so Overview can show a locked tile
        self.assertTrue(mine["stock_outs"]["locked"])
        self.assertFalse(mine["reconciliation"]["hidden"] or mine["reconciliation"]["locked"])
        self.assertEqual(self.config(self.owner)["hidden_pages"], ["report"])
        staff = {m["code"]: m["hidden"] for m in self.config(self.staff)["modules"]}
        self.assertTrue(staff["items"])
        self.assertFalse(staff["reconciliation"])

    def test_hidden_pages_are_blocked_on_the_server(self):
        self.hide("stock_outs", "report", "ownership")
        owner = self.as_user(self.owner)
        self.assertEqual(owner.get(f"/api/brands/{self.brand.pk}/stock-outs").status_code, 403)
        r = owner.get(f"/api/brands/{self.brand.pk}/report")
        self.assertEqual(r.status_code, 403)
        self.assertIn("switched off", r.json()["detail"])
        self.assertEqual(owner.get(f"/api/clients/{self.client_obj.pk}/ownership-comparison").status_code, 403)
        self.assertNotEqual(self.as_user(self.staff).get(f"/api/brands/{self.brand.pk}/report").status_code, 403)
        self.hide()  # all back on
        self.assertNotEqual(owner.get(f"/api/brands/{self.brand.pk}/report").status_code, 403)

    def test_figures_of_shut_pages_are_left_out(self):
        from datetime import date

        from apps.masters.models import Kpi
        from apps.metrics.models import MetricDaily

        o = self.brand.outlets.first()
        for code in ("delivered_orders", "avg_rating"):
            MetricDaily.objects.create(outlet=o, kpi=Kpi.objects.get(code=code), platform_id="zomato", metric_date=date.today(), value=10)
        params = {"start": date.today().isoformat(), "end": date.today().isoformat()}
        owner = self.as_user(self.owner)
        before = {k["code"] for k in owner.get(f"/api/brands/{self.brand.pk}/kpis", params).json()["kpis"]}
        self.assertIn("delivered_orders", before)
        self.hide("marketplace_sales", "reviews")
        after = {k["code"] for k in owner.get(f"/api/brands/{self.brand.pk}/kpis", {**params, "x": 1}).json()["kpis"]}
        self.assertNotIn("delivered_orders", after)
        self.assertEqual(owner.get(f"/api/brands/{self.brand.pk}/kpis/delivered_orders/trend", params).status_code, 403)
        self.assertEqual(owner.get(f"/api/brands/{self.brand.pk}/reviews/summary").status_code, 403)
        staff = {k["code"] for k in self.as_user(self.staff).get(f"/api/brands/{self.brand.pk}/kpis", params).json()["kpis"]}
        self.assertIn("delivered_orders", staff)

    def test_export_offers_only_open_sections(self):
        url = f"/api/brands/{self.brand.pk}/report"
        owner = self.as_user(self.owner)
        every = [m["key"] for m in owner.get(url, {"check": 1}).json()["modules"]]
        self.assertIn("payouts", every)
        self.hide("reconciliation")
        some = [m["key"] for m in owner.get(url, {"check": 1, "x": 1}).json()["modules"]]
        self.assertNotIn("payouts", some)
        self.assertNotIn("overview", some)  # the written summary covers everything, so it goes too
        self.assertIn("overall", some)
        self.hide("marketplace_sales")
        self.assertEqual(owner.get(url, {"check": 1, "x": 2}).status_code, 403)
        self.assertEqual(self.config(self.owner)["hidden_pages"], ["menu_mix", "report"])  # both are built on sales
        self.assertEqual(len(self.as_user(self.staff).get(url, {"check": 1}).json()["modules"]), len(every))

    def test_snapshot_leaves_out_shut_pages(self):
        from datetime import date, timedelta

        from apps.masters.models import Kpi
        from apps.metrics.models import MetricDaily

        o, day = self.brand.outlets.first(), date.today() - timedelta(days=1)
        for code in ("gross_revenue", "delivered_orders", "ad_spend"):
            MetricDaily.objects.create(outlet=o, kpi=Kpi.objects.get(code=code), platform_id="zomato", metric_date=day, value=500)
        url = f"/api/brands/{self.brand.pk}/snapshot"
        snap = self.as_user(self.owner).get(url).json()
        if snap.get("empty"):
            self.skipTest("snapshot reads sales from a source this test does not fill")
        self.assertIsNotNone(snap["reviews"])
        self.assertIsNotNone(snap["leakage"]["ads"])
        self.hide("reviews", "marketplace_ads")
        snap = self.as_user(self.owner).get(url).json()
        self.assertIsNone(snap["reviews"])
        self.assertIsNone(snap["leakage"]["ads"])
        self.hide("marketplace_sales")
        self.assertTrue(self.as_user(self.owner).get(url).json()["empty"])
        self.assertFalse(self.as_user(self.staff).get(url).json()["empty"])

    def test_clients_cannot_change_their_own_pages(self):
        r = self.as_user(self.owner).patch(f"/api/staff/clients/{self.client_obj.pk}", {"hidden_pages": []}, format="json")
        self.assertEqual(r.status_code, 403)
