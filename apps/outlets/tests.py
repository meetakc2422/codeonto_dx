"""Who can see and change what: owners, outlet managers, viewers and other clients."""

import re
from datetime import date
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import TestCase, override_settings
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework.test import APIClient

from apps.alerts.models import Alert
from apps.assistant.db import scope_value
from apps.listings.models import ListingProfile
from apps.masters.models import Industry, Kpi, Platform
from apps.metrics.models import MetricDaily
from apps.payouts.models import PayoutCycle
from apps.reviews.models import Review
from apps.stockouts.models import StockOut

from .models import Brand, BrandOutlet, Client, ClientUser, SwiggyOutlet, ZomatoOutlet

User = get_user_model()
PASSWORD = "Strong-pass-4821!"
SECRET = "test-scope-secret"


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.industry = Industry.objects.first()
        cls.platform = Platform.objects.get(code="zomato")
        cls.kpi = Kpi.objects.filter(aggregation="sum").first()
        cls.acme, cls.other = Client.objects.create(name="Acme"), Client.objects.create(name="Other")
        cls.brand_a = Brand.objects.create(client=cls.acme, name="Brand A", industry=cls.industry)
        cls.brand_b = Brand.objects.create(client=cls.acme, name="Brand B", industry=cls.industry)
        cls.brand_z = Brand.objects.create(client=cls.other, name="Brand Z", industry=cls.industry)
        cls.mine = BrandOutlet.objects.create(brand=cls.brand_a, outlet_name="Mine")
        cls.sibling = BrandOutlet.objects.create(brand=cls.brand_a, outlet_name="Sibling")
        cls.far = BrandOutlet.objects.create(brand=cls.brand_b, outlet_name="Far")
        cls.foreign = BrandOutlet.objects.create(brand=cls.brand_z, outlet_name="Foreign")
        cls.owner = cls.login("owner", cls.acme, "admin")
        cls.manager = cls.login("manager", cls.acme, "manager", [cls.mine])
        cls.viewer = cls.login("viewer", cls.acme, "viewer")
        cls.other_owner = cls.login("other_owner", cls.other, "admin")
        cls.staff = User.objects.create_user("staff", password=PASSWORD, is_staff=True)  # Brands & Outlets is set up by SocialSpork staff
        cls.today = date.today()
        for value, o in enumerate((cls.mine, cls.sibling, cls.far, cls.foreign), start=1):
            cls.seed(o, value)

    @classmethod
    def login(cls, username, client, role, outlets=()):
        user = User.objects.create_user(username, password=PASSWORD)
        ClientUser.objects.create(user=user, client=client, role=role).outlets.set(outlets)
        return user

    @classmethod
    def seed(cls, o, value):
        now = timezone.now()
        Review.objects.create(outlet=o, platform=cls.platform, external_review_id=f"r{o.pk}", body=o.outlet_name, rating=4, reviewed_at=now)
        MetricDaily.objects.create(outlet=o, platform=cls.platform, kpi=cls.kpi, metric_date=cls.today, value=value)
        StockOut.objects.create(outlet=o, platform=cls.platform, item_name=f"Item {o.outlet_name}", category="Mains", log_date=cls.today,
                                first_detected_at=now, last_detected_at=now)
        Alert.objects.create(outlet=o, kind="test", title=o.outlet_name)
        ListingProfile.objects.create(outlet=o, platform=cls.platform, title=o.outlet_name, fetched_at=now)

    def as_user(self, user):
        c = APIClient()
        c.force_login(user)
        return c


class ManagerDataTests(Base):
    def setUp(self):
        self.c = self.as_user(self.manager)

    def brand_url(self, tail, brand=None):
        return f"/api/brands/{(brand or self.brand_a).pk}/{tail}"

    def test_sees_only_brands_with_assigned_outlets(self):
        self.assertEqual([b["name"] for b in self.c.get("/api/brands").json()], ["Brand A"])
        for tail in ("config", "outlets", "reviews", "kpis", "alerts", "listings", "stock-outs"):
            self.assertEqual(self.c.get(self.brand_url(tail, self.brand_b)).status_code, 404, tail)
            self.assertEqual(self.c.get(self.brand_url(tail, self.brand_z)).status_code, 404, tail)

    def test_every_list_contains_only_assigned_outlets(self):
        for tail in ("reviews", "alerts", "listings", "stock-outs"):
            rows = self.c.get(self.brand_url(tail)).json()
            self.assertEqual({r["outlet_id"] for r in rows}, {self.mine.pk}, tail)
        self.assertEqual([o["id"] for o in self.c.get(self.brand_url("outlets")).json()["outlets"]], [self.mine.pk])

    def test_asking_for_another_outlet_returns_nothing(self):
        q = {"outlet_id": self.sibling.pk}
        for tail in ("reviews", "alerts", "listings", "stock-outs"):
            self.assertEqual(self.c.get(self.brand_url(tail), q).json(), [], tail)
        self.assertEqual(self.c.get(self.brand_url("reviews/summary"), q).json()["total"], 0)
        self.assertEqual(self.c.get(self.brand_url("stock-outs/summary"), q).json()["events"], 0)
        self.assertEqual(self.c.get(self.brand_url("kpis"), q).json()["kpis"], [])
        self.assertEqual(self.c.get(self.brand_url(f"kpis/{self.kpi.code}/trend"), q).json(), [])

    def test_totals_count_only_assigned_outlets(self):
        self.assertEqual(self.c.get(self.brand_url("reviews/summary")).json()["total"], 1)
        summary = self.c.get(self.brand_url("stock-outs/summary")).json()
        self.assertEqual((summary["events"], [r["outlet"] for r in summary["by_outlet"]]), (1, ["Mine"]))
        kpi = next(k for k in self.c.get(self.brand_url("kpis")).json()["kpis"] if k["code"] == self.kpi.code)
        self.assertEqual(kpi["value"], 1.0)  # Mine's 1, not Sibling's 2 added on top
        trend = self.c.get(self.brand_url(f"kpis/{self.kpi.code}/trend")).json()
        self.assertEqual([r["value"] for r in trend], [1.0])
        board = self.c.get(self.brand_url(f"leaderboard/{self.kpi.code}")).json()
        self.assertEqual([r["id"] for r in board], [self.mine.pk])

    def test_export_contains_only_assigned_outlets(self):
        from openpyxl import load_workbook

        res = self.c.get(self.brand_url("stock-outs/export"))
        book = load_workbook(BytesIO(res.content))
        # the export is an insights workbook now: one row per dish and per outlet, only for the assigned outlets
        self.assertEqual([r[0] for r in book["By dish"].iter_rows(min_row=2, values_only=True)], ["Item Mine"])
        self.assertEqual(len(list(book["By outlet"].iter_rows(min_row=2, values_only=True))), 1)

    def test_config_platforms_come_from_assigned_outlets_only(self):
        self.assertEqual(self.c.get(self.brand_url("config")).json()["connected_platforms"], [])
        owner = self.as_user(self.owner)
        self.assertEqual(owner.get(self.brand_url("config")).json()["connected_platforms"], [])
        zomato = ZomatoOutlet.objects.create(res_id="z1", name="Sibling", client=self.acme)
        BrandOutlet.objects.filter(pk=self.sibling.pk).update(zomato=zomato)
        self.assertEqual(self.c.get(self.brand_url("config")).json()["connected_platforms"], [])
        self.assertEqual([p["code"] for p in owner.get(self.brand_url("config")).json()["connected_platforms"]], ["zomato"])

    def test_replies_only_on_assigned_outlets(self):
        mine = Review.objects.get(outlet=self.mine)
        self.assertEqual(self.c.post(f"/api/reviews/{mine.pk}/replies", {"body": "Thanks"}, format="json").status_code, 201)
        for o in (self.sibling, self.far, self.foreign):
            review = Review.objects.get(outlet=o)
            self.assertEqual(self.c.post(f"/api/reviews/{review.pk}/replies", {"body": "x"}, format="json").status_code, 404, o)

    def test_cannot_change_setup_or_read_client_wide_data(self):
        self.assertEqual(self.c.post("/api/brands", {"name": "New", "industry_code": self.industry.code}, format="json").status_code, 403)
        self.assertEqual(self.c.patch(self.brand_url("").rstrip("/"), {"name": "Renamed"}, format="json").status_code, 403)
        self.assertEqual(self.c.put(self.brand_url("outlets"), {"outlets": []}, format="json").status_code, 403)
        self.assertEqual(self.c.post(self.brand_url("outlets/import"), {"csv": "a"}, format="json").status_code, 403)
        self.assertEqual(self.c.post(self.brand_url("rollups/reviews")).status_code, 403)
        self.assertEqual(self.c.get("/api/catalog/zomato").status_code, 403)
        self.assertEqual(self.c.get(f"/api/clients/{self.acme.pk}/google").status_code, 403)
        self.assertEqual(self.c.get("/api/google/connect", {"client_id": self.acme.pk}).status_code, 403)
        self.assertEqual(self.c.get(f"/api/clients/{self.acme.pk}/team").status_code, 403)

    def test_no_assignments_sees_nothing(self):
        self.manager.client_membership.outlets.clear()
        self.assertEqual(self.c.get("/api/brands").json(), [])
        self.assertEqual(self.c.get(self.brand_url("reviews")).status_code, 404)

    def test_assignment_to_another_clients_outlet_gives_nothing(self):
        self.manager.client_membership.outlets.set([self.foreign])
        self.assertEqual(self.c.get("/api/brands").json(), [])
        self.assertEqual(self.c.get(self.brand_url("reviews", self.brand_z)).status_code, 404)


class OtherRolesTests(Base):
    def test_owner_sees_all_their_brands_and_outlets_but_no_other_client(self):
        c = self.as_user(self.owner)
        self.assertEqual({b["name"] for b in c.get("/api/brands").json()}, {"Brand A", "Brand B"})
        ids = {r["outlet_id"] for r in c.get(f"/api/brands/{self.brand_a.pk}/reviews").json()}
        self.assertEqual(ids, {self.mine.pk, self.sibling.pk})
        kpi = next(k for k in c.get(f"/api/brands/{self.brand_a.pk}/kpis").json()["kpis"] if k["code"] == self.kpi.code)
        self.assertEqual(kpi["value"], 3.0)
        self.assertEqual(c.get(f"/api/brands/{self.brand_z.pk}/reviews").status_code, 404)

    def test_only_staff_create_and_change_brands_and_outlets(self):
        body = {"name": "New", "industry_code": self.industry.code}
        self.assertEqual(self.as_user(self.owner).post("/api/brands", body, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.owner).patch(f"/api/brands/{self.brand_a.pk}", {"name": "Renamed"}, format="json").status_code, 403)
        url = f"/api/brands/{self.brand_a.pk}/outlets"
        self.assertEqual(self.as_user(self.owner).put(url, {"outlets": [{"id": self.sibling.pk, "outlet_name": "Sibling"}]}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.owner).post(f"{url}/import", {"csv": "zomato_res_id\n1\n"}, format="json").status_code, 403)
        self.assertEqual(self.as_user(self.owner).get(f"{url}/link-suggestions").status_code, 403)
        self.assertEqual(self.as_user(self.owner).get(url).status_code, 200)  # reading them still works for the client
        res = self.as_user(self.staff).post("/api/brands", {**body, "client_id": self.acme.pk}, format="json")
        self.assertEqual(res.status_code, 201)

    def test_viewer_reads_whole_client_but_changes_nothing(self):
        c = self.as_user(self.viewer)
        self.assertEqual({b["name"] for b in c.get("/api/brands").json()}, {"Brand A", "Brand B"})
        self.assertEqual(len(c.get(f"/api/brands/{self.brand_a.pk}/reviews").json()), 2)
        review = Review.objects.get(outlet=self.mine)
        self.assertEqual(c.post(f"/api/reviews/{review.pk}/replies", {"body": "x"}, format="json").status_code, 403)
        self.assertEqual(c.get(f"/api/clients/{self.acme.pk}/team").status_code, 403)

    def test_me_tells_the_dashboard_what_to_show(self):
        me = self.as_user(self.manager).get("/api/auth/me").json()
        self.assertEqual((me["can_edit"], me["can_manage"], me["outlet_limited"]), (True, False, True))
        me = self.as_user(self.owner).get("/api/auth/me").json()
        self.assertEqual((me["can_edit"], me["can_manage"], me["outlet_limited"]), (True, True, False))


class TeamTests(Base):
    def setUp(self):
        self.c = self.as_user(self.owner)
        self.url = f"/api/clients/{self.acme.pk}/team"

    def body(self, **over):
        return {"username": "new_mgr", "name": "New Manager", "password": PASSWORD, "role": "manager",
                "outlet_ids": [self.sibling.pk], **over}

    def test_owner_creates_manager_who_can_log_in_and_sees_only_that_outlet(self):
        self.assertEqual(self.c.post(self.url, self.body(), format="json").status_code, 201)
        fresh = APIClient()
        self.assertEqual(fresh.post("/api/auth/login", {"username": "new_mgr", "password": PASSWORD}, format="json").status_code, 200)
        rows = fresh.get(f"/api/brands/{self.brand_a.pk}/reviews").json()
        self.assertEqual({r["outlet_id"] for r in rows}, {self.sibling.pk})

    def test_list_shows_own_client_only_with_outlets_across_brands(self):
        data = self.c.get(self.url).json()
        self.assertEqual({u["username"] for u in data["users"]}, {"owner", "manager", "viewer"})
        self.assertEqual({b["name"] for b in data["brands"]}, {"Brand A", "Brand B"})
        self.assertEqual(next(u for u in data["users"] if u["username"] == "manager")["outlet_ids"], [self.mine.pk])

    def test_outlet_picker_names_outlets_by_area(self):
        BrandOutlet.objects.filter(pk=self.mine.pk).update(area="Rohini")
        outlets = {o["id"]: o["name"] for b in self.c.get(self.url).json()["brands"] for o in b["outlets"]}
        self.assertEqual((outlets[self.mine.pk], outlets[self.sibling.pk]), ("Rohini", "Sibling"))

    def test_manager_needs_outlets_from_this_client(self):
        self.assertEqual(self.c.post(self.url, self.body(outlet_ids=[]), format="json").status_code, 400)
        self.assertEqual(self.c.post(self.url, self.body(outlet_ids=[self.foreign.pk]), format="json").status_code, 400)
        self.assertEqual(self.c.post(self.url, self.body(outlet_ids="1"), format="json").status_code, 400)
        self.assertFalse(User.objects.filter(username="new_mgr").exists())

    def test_weak_password_and_taken_username_rejected(self):
        self.assertEqual(self.c.post(self.url, self.body(password="12345"), format="json").status_code, 400)
        self.assertEqual(self.c.post(self.url, self.body(username="MANAGER"), format="json").status_code, 400)

    def test_can_move_manager_across_brands(self):
        res = self.c.patch(f"{self.url}/{self.manager.pk}", {"outlet_ids": [self.mine.pk, self.far.pk]}, format="json")
        self.assertEqual(res.status_code, 200)
        m = self.as_user(self.manager)
        self.assertEqual({b["name"] for b in m.get("/api/brands").json()}, {"Brand A", "Brand B"})

    def test_removing_all_outlets_from_manager_is_rejected(self):
        res = self.c.patch(f"{self.url}/{self.manager.pk}", {"outlet_ids": []}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_viewer_cannot_become_manager_without_outlets(self):
        res = self.c.patch(f"{self.url}/{self.viewer.pk}", {"role": "manager"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.viewer.client_membership.refresh_from_db()
        self.assertEqual(self.viewer.client_membership.role, "viewer")

    def test_failed_password_changes_nothing(self):
        res = self.c.patch(f"{self.url}/{self.manager.pk}", {"role": "viewer", "password": "12345"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.manager.client_membership.refresh_from_db()
        self.assertEqual(self.manager.client_membership.role, "manager")

    def test_disable_signs_out_and_password_reset_works(self):
        m = self.as_user(self.manager)
        self.assertEqual(self.c.patch(f"{self.url}/{self.manager.pk}", {"is_active": False}, format="json").status_code, 200)
        self.assertEqual(m.get("/api/brands").status_code, 401)
        self.assertEqual(self.c.patch(f"{self.url}/{self.manager.pk}", {"is_active": True, "password": "Another-pass-7395!"}, format="json").status_code, 200)
        self.assertEqual(APIClient().post("/api/auth/login", {"username": "manager", "password": "Another-pass-7395!"}, format="json").status_code, 200)

    def test_owner_cannot_change_own_login_here(self):
        for body in ({"role": "viewer"}, {"is_active": False}, {"password": "Another-pass-7395!"}):
            self.assertEqual(self.c.patch(f"{self.url}/{self.owner.pk}", body, format="json").status_code, 400)

    def test_cannot_reach_another_clients_team(self):
        other_url = f"/api/clients/{self.other.pk}/team"
        self.assertEqual(self.c.get(other_url).status_code, 404)
        self.assertEqual(self.c.post(other_url, self.body(), format="json").status_code, 404)
        self.assertEqual(self.c.patch(f"{other_url}/{self.other_owner.pk}", {"password": PASSWORD}, format="json").status_code, 404)
        self.assertEqual(self.c.patch(f"{self.url}/{self.other_owner.pk}", {"password": PASSWORD}, format="json").status_code, 404)

    def test_owner_cannot_take_over_a_linked_staff_login(self):
        boss = User.objects.create_superuser("boss", password=PASSWORD)
        ClientUser.objects.create(user=boss, client=self.acme, role="viewer")
        res = self.c.patch(f"{self.url}/{boss.pk}", {"password": "Another-pass-7395!"}, format="json")
        self.assertEqual(res.status_code, 403)
        boss.refresh_from_db()
        self.assertTrue(boss.check_password(PASSWORD))

    def test_staff_can_manage_any_clients_team(self):
        staff = self.as_user(User.objects.create_user("ss_staff", password=PASSWORD, is_staff=True))
        url = f"/api/clients/{self.other.pk}/team"
        self.assertEqual(staff.get(url).status_code, 200)
        self.assertEqual(staff.post(url, self.body(role="admin", outlet_ids=[]), format="json").status_code, 201)

    def test_staff_cannot_make_a_manager_without_outlets(self):
        staff = self.as_user(User.objects.create_user("ss_staff", password=PASSWORD, is_staff=True))
        res = staff.patch(f"/api/clients/{self.other.pk}/team/{self.other_owner.pk}", {"role": "manager"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.other_owner.client_membership.refresh_from_db()
        self.assertEqual(self.other_owner.client_membership.role, "admin")
        self.assertEqual(staff.post(f"/api/clients/{self.other.pk}/team", self.body(outlet_ids=[]), format="json").status_code, 400)

    def test_only_staff_can_delete_a_login(self):
        self.assertEqual(self.c.delete(f"{self.url}/{self.viewer.pk}").status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.viewer.pk).exists())
        staff = self.as_user(User.objects.create_user("ss_staff", password=PASSWORD, is_staff=True))
        self.assertEqual(staff.delete(f"{self.url}/{self.viewer.pk}").status_code, 200)
        self.assertFalse(User.objects.filter(pk=self.viewer.pk).exists())

    def test_old_staff_login_endpoints_are_gone(self):
        staff = self.as_user(User.objects.create_user("ss_staff", password=PASSWORD, is_staff=True))
        self.assertEqual(staff.post(f"/api/staff/clients/{self.acme.pk}/users", self.body(), format="json").status_code, 404)
        self.assertEqual(staff.patch(f"/api/staff/clients/{self.acme.pk}/users/{self.manager.pk}", {"role": "viewer"}, format="json").status_code, 404)

    def test_client_page_still_lists_logins(self):
        staff = self.as_user(User.objects.create_user("ss_staff", password=PASSWORD, is_staff=True))
        users = staff.get(f"/api/staff/clients/{self.acme.pk}").json()["user_list"]
        self.assertEqual({u["username"] for u in users}, {"owner", "manager", "viewer"})


@override_settings(ASSISTANT_SCOPE_SECRET=SECRET)
class AssistantScopeTests(Base):
    """The views the assistant reads, under the same signed scope the server sets."""

    VIEWS = ("outlets", "reviews", "metrics_daily", "stock_outs", "listing_profiles", "alerts")

    def setUp(self):
        with connection.cursor() as cur:
            cur.execute("DELETE FROM assistant.scope_secret")
            cur.execute("INSERT INTO assistant.scope_secret (secret) VALUES (%s)", [SECRET])

    def query(self, scope, sql):
        with connection.cursor() as cur:
            cur.execute("SELECT set_config('app.scope', %s, true)", [scope])
            cur.execute(sql)
            return cur.fetchall()

    def outlets_in(self, scope, view):
        return {r[0] for r in self.query(scope, f"SELECT DISTINCT outlet_id FROM assistant.{view}")}

    def test_manager_scope_shows_only_assigned_outlets(self):
        scope = scope_value(self.acme.pk, [self.mine.pk])
        for view in self.VIEWS:
            self.assertEqual(self.outlets_in(scope, view), {self.mine.pk}, view)
        self.assertEqual([r[0] for r in self.query(scope, "SELECT brand FROM assistant.brands")], ["Brand A"])
        Review.objects.get(outlet=self.sibling).replies.create(body="hidden")
        self.assertEqual(self.query(scope, "SELECT reply_id FROM assistant.review_replies"), [])

    def test_owner_scope_shows_whole_client_and_empty_brands(self):
        Brand.objects.create(client=self.acme, name="Empty", industry=self.industry)
        scope = scope_value(self.acme.pk)
        for view in self.VIEWS:
            self.assertEqual(self.outlets_in(scope, view), {self.mine.pk, self.sibling.pk, self.far.pk}, view)
        self.assertEqual({r[0] for r in self.query(scope, "SELECT brand FROM assistant.brands")}, {"Brand A", "Brand B", "Empty"})

    def test_staff_scope_shows_everything(self):
        self.assertIn(self.foreign.pk, self.outlets_in(scope_value(None), "outlets"))

    def test_no_outlets_shows_nothing(self):
        scope = scope_value(self.acme.pk, [])
        for view in self.VIEWS:
            self.assertEqual(self.outlets_in(scope, view), set(), view)
        self.assertEqual(self.query(scope, "SELECT brand FROM assistant.brands"), [])

    def test_outlet_of_another_client_in_scope_is_ignored(self):
        self.assertEqual(self.outlets_in(scope_value(self.acme.pk, [self.foreign.pk]), "reviews"), set())

    def test_forged_scope_shows_nothing(self):
        real_sig = scope_value(self.acme.pk, [self.mine.pk]).split(":")[1]
        for forged in (f"{self.acme.pk}:{real_sig}", f"{self.acme.pk}/{self.mine.pk},{self.far.pk}:{real_sig}", f"*:{real_sig}", str(self.acme.pk)):
            for view in self.VIEWS:
                self.assertEqual(self.outlets_in(forged, view), set(), (forged, view))


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", DASHBOARD_URL="https://app.example.test")
class PasswordResetTests(Base):
    def setUp(self):
        from unittest import mock

        cache.clear()
        self.owner.email = "owner@example.test"
        self.owner.save()
        patcher = mock.patch("apps.outlets.auth_api._send_in_background", lambda message: message.send())
        patcher.start()
        self.addCleanup(patcher.stop)
        self.c = APIClient()

    def forgot(self, identifier):
        res = self.c.post("/api/auth/password/forgot", {"identifier": identifier}, format="json")
        self.assertEqual((res.status_code, res.json()), (200, {"ok": True}))

    def link(self):
        match = re.search(r"https://app\.example\.test/#/reset\?uid=([\w-]+)&token=([\w-]+)", mail.outbox[-1].body)
        return match.group(1), match.group(2)

    def reset(self, uid, token, password="Another-pass-7395!"):
        return self.c.post("/api/auth/password/reset", {"uid": uid, "token": token, "new_password": password}, format="json")

    def can_log_in(self, password):
        return APIClient().post("/api/auth/login", {"username": "owner", "password": password}, format="json").status_code == 200

    def test_username_or_email_sends_link_to_the_saved_address(self):
        for identifier in ("owner", "OWNER@example.test"):
            self.forgot(identifier)
            self.assertEqual(mail.outbox[-1].to, ["owner@example.test"])
        self.assertEqual(len(mail.outbox), 2)

    def test_unknown_login_gets_same_answer_and_no_mail(self):
        self.forgot("nobody")
        self.forgot("")
        self.assertEqual(mail.outbox, [])

    def test_login_without_email_or_disabled_gets_no_mail(self):
        self.forgot("manager")  # no email saved
        self.owner.is_active = False
        self.owner.save()
        self.forgot("owner")
        self.assertEqual(mail.outbox, [])

    def test_blank_email_cannot_match_logins_without_email(self):
        self.forgot("   ")
        self.assertEqual(mail.outbox, [])

    def test_link_changes_password_once_and_signs_out_other_sessions(self):
        session = self.as_user(self.owner)
        self.forgot("owner")
        uid, token = self.link()
        self.assertEqual(self.reset(uid, token).status_code, 200)
        self.assertTrue(self.can_log_in("Another-pass-7395!"))
        self.assertFalse(self.can_log_in(PASSWORD))
        self.assertEqual(session.get("/api/brands").status_code, 401)
        self.assertEqual(self.reset(uid, token, "Third-pass-2846!").status_code, 400)
        self.assertTrue(self.can_log_in("Another-pass-7395!"))

    def test_bad_links_rejected(self):
        self.forgot("owner")
        uid, token = self.link()
        other_uid = urlsafe_base64_encode(force_bytes(self.manager.pk))
        for bad_uid, bad_token in ((uid, "nope"), (other_uid, token), ("!!!", token), ("", ""), (urlsafe_base64_encode(b"abc"), token)):
            self.assertEqual(self.reset(bad_uid, bad_token).status_code, 400, (bad_uid, bad_token))
        self.assertTrue(self.can_log_in(PASSWORD))

    def test_expired_link_rejected(self):
        self.forgot("owner")
        uid, token = self.link()
        with override_settings(PASSWORD_RESET_TIMEOUT=-1):
            self.assertEqual(self.reset(uid, token).status_code, 400)

    def test_disabled_login_cannot_use_a_link(self):
        self.forgot("owner")
        uid, token = self.link()
        User.objects.filter(pk=self.owner.pk).update(is_active=False)
        self.assertEqual(self.reset(uid, token).status_code, 400)

    def test_weak_password_rejected_and_link_still_works(self):
        self.forgot("owner")
        uid, token = self.link()
        self.assertEqual(self.reset(uid, token, "12345").status_code, 400)
        self.assertEqual(self.reset(uid, token, "").status_code, 400)
        self.assertEqual(self.reset(uid, token).status_code, 200)

    def test_mails_limited_per_hour(self):
        for _ in range(6):
            self.forgot("owner")
        self.assertEqual(len(mail.outbox), 3)

    def test_works_while_logged_in_as_someone_else(self):
        self.forgot("owner")
        uid, token = self.link()
        self.c = self.as_user(self.manager)
        self.assertEqual(self.reset(uid, token).status_code, 200)


class PasswordRulesTests(Base):
    def test_password_may_resemble_the_username_but_weak_ones_are_still_refused(self):
        c = self.as_user(self.owner)
        url = f"/api/clients/{self.acme.pk}/team/{self.manager.pk}"
        self.assertEqual(c.patch(url, {"password": "manager_ss"}, format="json").status_code, 200)
        self.assertEqual(c.patch(url, {"password": "short"}, format="json").status_code, 400)
        self.assertEqual(c.patch(url, {"password": "password"}, format="json").status_code, 400)
        self.assertEqual(c.patch(url, {"password": "4829173650"}, format="json").status_code, 400)


class OtpLoginTests(TestCase):
    def setUp(self):
        from unittest import mock
        from django.contrib.auth import get_user_model
        self.user = get_user_model().objects.create_user("otpuser", email="otp@example.com", password="x-Strong-pass-1")
        self.c = APIClient()
        patcher = mock.patch("apps.outlets.auth_api._send_in_background", side_effect=lambda m: m.send())
        patcher.start()
        self.addCleanup(patcher.stop)

    def _code(self):
        import re
        from django.core import mail
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].subject).group(1)

    def test_code_signs_in_once(self):
        from django.core import mail
        self.assertEqual(self.c.post("/api/auth/otp/request", {"identifier": "OTP@example.com"}, format="json").status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        code = self._code()
        self.assertEqual(self.c.post("/api/auth/otp/verify", {"identifier": "otp@example.com", "code": "000000" if code != "000000" else "111111"}, format="json").status_code, 400)
        r = self.c.post("/api/auth/otp/verify", {"identifier": "otp@example.com", "code": code}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.c.get("/api/auth/me").status_code, 200)
        self.assertEqual(APIClient().post("/api/auth/otp/verify", {"identifier": "otp@example.com", "code": code}, format="json").status_code, 400)

    def test_unknown_email_same_answer_no_mail(self):
        from django.core import mail
        self.assertEqual(self.c.post("/api/auth/otp/request", {"identifier": "nobody@example.com"}, format="json").status_code, 200)
        self.assertEqual(len(mail.outbox), 0)

    def test_one_code_a_minute_and_dies_after_wrong_guesses(self):
        from django.core import mail
        self.c.post("/api/auth/otp/request", {"identifier": "otp@example.com"}, format="json")
        self.c.post("/api/auth/otp/request", {"identifier": "otp@example.com"}, format="json")
        self.assertEqual(len(mail.outbox), 1)
        code = self._code()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.c.post("/api/auth/otp/verify", {"identifier": "otp@example.com", "code": wrong}, format="json")
        self.assertEqual(self.c.post("/api/auth/otp/verify", {"identifier": "otp@example.com", "code": code}, format="json").status_code, 400)


class OwnershipTests(Base):
    """COCO / FOCO marks: saved from the outlets screen, and in bulk by res id across the client's brands."""

    def setUp(self):
        for outlet, res_id in ((self.mine, "111"), (self.far, "222"), (self.foreign, "999")):
            outlet.zomato = ZomatoOutlet.objects.create(res_id=res_id, name=res_id, client=outlet.brand.client)
            outlet.save()

    def upload(self, user, csv, commit=True):
        return self.as_user(user).post(f"/api/brands/{self.brand_a.pk}/outlets/import", {"csv": csv, "commit": commit}, format="json")

    def marks(self):
        return [BrandOutlet.objects.get(pk=o.pk).ownership for o in (self.mine, self.sibling, self.far, self.foreign)]

    def test_bulk_marks_by_res_id_across_the_clients_brands_only(self):
        res = self.upload(self.staff, "reference_name,zomato_res_id,ownership\nx,111,COCO\ny,222,Franchise owned\n").json()
        self.assertTrue(res["committed"], res)
        self.assertEqual(self.marks(), ["coco", "", "foco", ""])
        self.assertEqual(BrandOutlet.objects.get(pk=self.mine.pk).zomato_id, "111")
        self.upload(self.staff, "zomato_res_id,ownership\n111,\n222,not set\n")  # blank keeps, "not set" clears
        self.assertEqual(self.marks(), ["coco", "", "", ""])

    def test_a_bad_row_saves_nothing(self):
        for bad in ("999,coco", "111,rented"):
            res = self.upload(self.staff, f"zomato_res_id,ownership\n222,foco\n{bad}\n").json()
            self.assertFalse(res["committed"])
            self.assertEqual(res["summary"]["errors"], 1)
        self.assertEqual(self.marks(), ["", "", "", ""])

    def test_full_upload_and_save_keep_the_mark_when_not_given(self):
        self.upload(self.staff, "store_name,ownership\nSibling,foco\n")
        self.upload(self.staff, "store_name,city\nSibling,Delhi\n")
        url = f"/api/brands/{self.brand_a.pk}/outlets"
        self.as_user(self.staff).put(url, {"outlets": [{"id": self.sibling.pk, "outlet_name": "Sibling"}]}, format="json")
        self.assertEqual(self.marks()[1], "foco")
        bad = self.as_user(self.staff).put(url, {"outlets": [{"id": self.sibling.pk, "outlet_name": "Sibling", "ownership": "x"}]}, format="json")
        self.assertEqual(bad.status_code, 400)

    def test_only_staff_may_change_it(self):
        for user in (self.owner, self.manager, self.viewer):
            self.assertEqual(self.upload(user, "zomato_res_id,ownership\n111,coco\n").status_code, 403)


class LinkByResIdTests(Base):
    """A sheet of Zomato and Swiggy res ids: add, move a Swiggy-only row over with its history, skip the doubtful ones."""

    def setUp(self):
        def zomato(o, rid):
            o.zomato = ZomatoOutlet.objects.create(res_id=rid, name=rid, client=self.acme)
            o.save()

        def swiggy(sid, client=None):
            return SwiggyOutlet.objects.create(swiggy_id=sid, name=sid, client=client or self.acme)

        zomato(self.mine, "111")
        zomato(self.far, "222")
        swiggy("S1")
        swiggy("SZ", self.other)
        self.alone = BrandOutlet.objects.create(brand=self.brand_a, outlet_name="Swiggy only", swiggy=swiggy("S2"), ownership="foco")
        self.manager.client_membership.outlets.add(self.alone)
        Review.objects.create(outlet=self.alone, platform=Platform.objects.get(code="swiggy"), external_review_id="sw1", body="x", rating=5,
                              reviewed_at=timezone.now())

    def upload(self, csv, commit=True):
        return self.as_user(self.staff).post(f"/api/brands/{self.brand_a.pk}/outlets/import", {"csv": csv, "commit": commit}, format="json").json()

    def test_adds_moves_and_skips(self):
        csv = "z_rid,s_rid,sr_no,city\n111,S2,1,Delhi\n222,S1,2,Delhi\n333,S9,3,Delhi\n"
        preview = self.upload(csv, commit=False)
        self.assertEqual([r["action"] for r in preview["rows"]], ["move", "add", "skip"])
        self.assertTrue(BrandOutlet.objects.filter(pk=self.alone.pk).exists())
        self.assertTrue(self.upload(csv)["committed"])
        mine, far = BrandOutlet.objects.get(pk=self.mine.pk), BrandOutlet.objects.get(pk=self.far.pk)
        self.assertEqual((mine.swiggy_id, far.swiggy_id, mine.ownership), ("S2", "S1", "foco"))
        self.assertEqual(Review.objects.get(external_review_id="sw1").outlet_id, mine.pk)
        self.assertIn(mine, self.manager.client_membership.outlets.all())
        self.assertFalse(BrandOutlet.objects.filter(pk=self.alone.pk).exists())

    def test_an_old_row_with_other_data_is_kept(self):
        Alert.objects.create(outlet=self.alone, kind="test", title="keep me")
        res = self.upload("zomato_res_id,swiggy_id\n111,S2\n")
        self.assertIn("kept", res["rows"][0]["note"])
        self.assertTrue(BrandOutlet.objects.filter(pk=self.alone.pk, swiggy=None).exists())

    def test_doubtful_rows_change_nothing(self):
        res = self.upload("zomato_res_id,swiggy_id\n111,SZ\n222,\n")
        self.assertFalse(res["committed"])
        self.assertEqual(res["summary"]["errors"], 2)
        self.upload("zomato_res_id,swiggy_id\n111,S1\n")
        self.assertIn("already has", self.upload("zomato_res_id,swiggy_id\n111,S2\n")["rows"][0]["errors"][0])


class OwnershipComparisonTests(Base):
    """COCO against FOCO across a client's brands: totals first, then rates."""

    def setUp(self):
        cache.clear()
        BrandOutlet.objects.filter(pk__in=[self.mine.pk, self.far.pk]).update(ownership="coco")
        BrandOutlet.objects.filter(pk__in=[self.sibling.pk, self.foreign.pk]).update(ownership="foco")
        MetricDaily.objects.all().delete()
        Review.objects.all().delete()
        kpi = {k.code: k for k in Kpi.objects.filter(code__in=["gross_revenue", "delivered_orders"])}
        for outlet, sales, orders in ((self.mine, 1000, 10), (self.far, 5000, 10), (self.sibling, 900, 3), (self.foreign, 99999, 9)):
            for code, value in (("gross_revenue", sales), ("delivered_orders", orders)):
                MetricDaily.objects.create(outlet=outlet, platform=self.platform, kpi=kpi[code], metric_date=self.today, value=value)

    def get(self, user, client=None):
        return self.as_user(user).get(f"/api/clients/{(client or self.acme).pk}/ownership-comparison")

    def test_totals_across_brands_and_rates_from_totals(self):
        d = self.get(self.owner).json()
        coco, foco = d["total"]["coco"], d["total"]["foco"]
        self.assertEqual((coco["outlets"], coco["sales"], coco["sales_per_outlet"], coco["avg_order_value"]), (2, 6000, 3000, 300))
        self.assertEqual((foco["outlets"], foco["sales"], foco["avg_order_value"]), (1, 900, 300))
        self.assertIsNone(foco["avg_rating"])  # no reviews: not zero
        self.assertEqual([b["name"] for b in d["brands"]], ["Brand A", "Brand B"])

    def test_payouts(self):
        for outlet, status, net in ((self.mine, "PAID", 700), (self.far, "TO BE PAID", 300), (self.sibling, "PAID", 100)):
            PayoutCycle.objects.create(outlet=outlet, platform=self.platform, start_date=self.today, end_date=self.today, status=status,
                                       net_payout=net, commissionable_total=1000, service_fee_total=200, fetched_at=timezone.now())
        coco = self.get(self.owner).json()["total"]["coco"]
        self.assertEqual((coco["paid"], coco["to_be_paid"], coco["payout_per_outlet"], coco["service_fee_pct"]), (700, 300, 500, 20))

    def test_payout_breakup(self):
        def pay(outlet, net, ads):
            PayoutCycle.objects.create(outlet=outlet, platform=self.platform, start_date=self.today, end_date=self.today, status="PAID",
                                       net_payout=net, fetched_at=timezone.now(), breakdown=[
                                           {"id": "net", "label": "Net order value", "value": 1000, "items": []},
                                           {"id": "ded", "label": "Deductions", "value": -ads, "items": [{"label": "Ads", "value": -ads}]}])
        pay(self.mine, 900, 100)
        pay(self.far, 800, 200)
        url = f"/api/clients/{self.acme.pk}/ownership-comparison/payouts"
        zomato = self.as_user(self.owner).get(url).json()["platforms"][0]
        ads = next(r for r in zomato["rows"] if r["label"] == "Ads")
        self.assertEqual(ads["coco"], {"amount": -300, "per_outlet": -150, "pct": 15})
        self.assertIsNone(ads["foco"])  # no payouts: unknown, not zero
        one = self.as_user(self.owner).get(url, {"brand": self.brand_b.pk}).json()["platforms"][0]
        self.assertEqual(one["sides"]["coco"]["outlets"], 1)
        self.assertEqual(self.as_user(self.other_owner).get(url).status_code, 404)
        self.assertEqual(self.as_user(self.owner).get(url + "/xlsx").status_code, 200)

    def test_access(self):
        self.assertEqual(self.get(self.other_owner).status_code, 404)
        d = self.get(self.manager).json()
        self.assertEqual((d["total"]["coco"]["sales"], d["total"]["foco"]["outlets"]), (1000, 0))


class AccountDeletionRequestTests(TestCase):
    def test_a_signed_in_user_asks_once_and_staff_are_emailed(self):
        from unittest import mock

        from django.contrib.auth import get_user_model

        from .models import AccountDeletionRequest

        user = get_user_model().objects.create_user("leaver", "leaver@example.com", "x-Pass-12345")
        self.assertIn(self.client.post("/api/auth/account/delete-request").status_code, (401, 403))
        self.client.force_login(user)
        with mock.patch("apps.outlets.auth_api._send_in_background") as send:
            self.assertEqual(self.client.post("/api/auth/account/delete-request").status_code, 200)
            self.assertEqual(self.client.post("/api/auth/account/delete-request").status_code, 200)
        self.assertEqual(AccountDeletionRequest.objects.filter(user=user).count(), 1)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args[0][0].to, ["operations@codeonto.com"])

    def test_the_support_page_is_public(self):
        self.assertEqual(self.client.get("/support").status_code, 200)
