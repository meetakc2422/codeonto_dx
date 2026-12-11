from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import RequestFactory, SimpleTestCase, TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from . import track
from .models import LoginAttempt, UserSession


class HelperTests(SimpleTestCase):
    def test_client_ip_trusts_only_the_address_nginx_added(self):
        rf = RequestFactory()
        r = rf.get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 49.36.179.159", REMOTE_ADDR="127.0.0.1")
        self.assertEqual(track.client_ip(r), "49.36.179.159")
        self.assertEqual(track.client_ip(rf.get("/", HTTP_X_REAL_IP="106.219.238.81", REMOTE_ADDR="127.0.0.1")), "106.219.238.81")
        self.assertEqual(track.client_ip(rf.get("/", REMOTE_ADDR="10.0.0.5")), "10.0.0.5")
        self.assertEqual(track.client_ip(rf.get("/", HTTP_X_FORWARDED_FOR="not-an-ip", REMOTE_ADDR="")), None)

    def test_device_label(self):
        mac_safari = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.6 Safari/605.1.15"
        mac_chrome = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
        self.assertEqual(track.device_label(mac_safari), "Mac · Safari")
        self.assertEqual(track.device_label(mac_chrome), "Mac · Chrome")
        self.assertEqual(track.device_label("okhttp/4.12.0"), "SocialSpork app")
        self.assertEqual(track.device_label(""), "")


class SignInTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user("owner", password="right-pass-123")
        cls.off = User.objects.create_user("gone", password="right-pass-123", is_active=False)
        cls.staff = User.objects.create_user("ops", password="x", is_staff=True)

    def login(self, username, password, ip="49.36.179.159"):
        return APIClient().post("/api/auth/login", {"username": username, "password": password}, format="json",
                                HTTP_X_FORWARDED_FOR=ip, HTTP_USER_AGENT="Mozilla/5.0 (Macintosh) Chrome/158.0.0.0 Safari/537.36")

    def test_right_wrong_and_unknown_logins_are_recorded(self):
        self.assertEqual(self.login("owner", "nope").status_code, 400)
        self.assertEqual(self.login("nobody", "nope").status_code, 400)
        self.assertEqual(self.login("owner", "right-pass-123").status_code, 200)
        a = list(LoginAttempt.objects.order_by("created_at", "id"))
        self.assertEqual([(x.username, x.user_id, x.success) for x in a],
                         [("owner", self.user.id, False), ("nobody", None, False), ("owner", self.user.id, True)])
        self.assertEqual((a[2].ip, a[2].device), ("49.36.179.159", "Mac · Chrome"))
        s = UserSession.objects.get(user=self.user)
        self.assertEqual((s.ip, s.seconds, s.ended_at), ("49.36.179.159", 0, None))

    def test_disabled_login_is_recorded_as_failed(self):
        self.login("gone", "right-pass-123")
        a = LoginAttempt.objects.get()
        self.assertEqual((a.user_id, a.success, a.reason), (self.off.id, False, "login disabled"))

    def test_mobile_app_login_starts_an_app_visit(self):
        r = APIClient().post("/api/auth/mobile/login", {"username": "owner", "password": "right-pass-123"}, format="json")
        self.assertEqual(r.status_code, 200)
        s = UserSession.objects.get(user=self.user)
        self.assertEqual(s.source, "app")
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.json()['token']}")
        c.post("/api/activity/ping", {"page": "reviews"}, format="json")
        self.assertEqual(UserSession.objects.filter(user=self.user).count(), 1)  # the ping found the visit the login started

    def test_a_tracking_failure_never_blocks_signing_in(self):
        with patch.object(LoginAttempt.objects, "create", side_effect=RuntimeError("db down")):
            self.assertEqual(self.login("owner", "right-pass-123").status_code, 200)


class PingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user("owner", password="right-pass-123")

    def setUp(self):
        self.c = APIClient()
        self.assertEqual(self.c.post("/api/auth/login", {"username": "owner", "password": "right-pass-123"}, format="json").status_code, 200)
        self.s = UserSession.objects.get(user=self.user)

    def back(self, seconds):
        UserSession.objects.filter(pk=self.s.pk).update(last_seen_at=timezone.now() - timedelta(seconds=seconds))

    def ping(self, page):
        self.assertEqual(self.c.post("/api/activity/ping", {"page": page}, format="json").status_code, 200)

    def test_pings_add_time_per_page_capped_per_ping(self):
        self.back(60)
        self.ping("reviews")
        self.back(600)  # ten minutes away from the screen, but within the visit: only PING_MAX counts
        self.ping("payouts")
        self.s.refresh_from_db()
        self.assertTrue(60 <= self.s.pages["reviews"] <= 62)
        self.assertEqual(self.s.pages["payouts"], track.PING_MAX)
        self.assertEqual(self.s.seconds, self.s.pages["reviews"] + self.s.pages["payouts"])

    def test_after_idle_a_new_visit_starts(self):
        self.back(16 * 60)
        self.ping("overview")
        self.assertEqual(UserSession.objects.filter(user=self.user).count(), 2)

    def test_logout_ends_the_visit(self):
        self.c.post("/api/auth/logout", {}, format="json")
        self.s.refresh_from_db()
        self.assertIsNotNone(self.s.ended_at)

    def test_ping_needs_a_login(self):
        self.assertEqual(APIClient().post("/api/activity/ping", {"page": "x"}, format="json").status_code, 401)


class StaffPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.owner = User.objects.create_user("owner", password="right-pass-123")
        cls.never = User.objects.create_user("never", password="x")
        cls.staff = User.objects.create_user("ops", password="x", is_staff=True)
        now = timezone.now()
        UserSession.objects.create(user=cls.owner, key="k1", started_at=now - timedelta(days=1), last_seen_at=now - timedelta(days=1), seconds=600,
                                   pages={"reviews": 600}, ip="49.36.179.159", device="Mac · Safari")
        UserSession.objects.create(user=cls.owner, key="k2", started_at=now, last_seen_at=now, seconds=300, pages={"payouts": 300})
        LoginAttempt.objects.create(user=cls.owner, username="owner", success=False, reason="wrong username or password")
        LoginAttempt.objects.create(username="hacker", success=False, reason="wrong username or password", ip="1.2.3.4")

    def c(self, user):
        c = APIClient()
        c.force_authenticate(user)
        return c

    def test_only_staff_can_see_it(self):
        for url in ("/api/staff/activity", "/api/staff/activity/attempts", f"/api/staff/activity/users/{self.owner.id}"):
            self.assertEqual(self.c(self.owner).get(url).status_code, 403, url)

    def test_users_summary(self):
        d = self.c(self.staff).get("/api/staff/activity", {"days": 30}).json()
        row = next(u for u in d["users"] if u["username"] == "owner")
        self.assertEqual((row["visits"], row["minutes"], row["avg_minutes"], row["failed_logins"]), (2, 15, 7.5, 1))
        self.assertEqual(row["active_days"], 2)
        never = next(u for u in d["users"] if u["username"] == "never")
        self.assertEqual((never["visits"], never["last_seen"]), (0, None))
        self.assertEqual(d["unknown_failed"], 1)

    def test_user_detail_and_failed_list(self):
        d = self.c(self.staff).get(f"/api/staff/activity/users/{self.owner.id}").json()
        self.assertEqual(len(d["sessions"]), 2)
        self.assertEqual(d["sessions"][0]["pages"], [{"page": "payouts", "minutes": 5.0}])
        failed = self.c(self.staff).get("/api/staff/activity/attempts", {"failed": 1}).json()["attempts"]
        self.assertEqual(sorted(a["username"] for a in failed), ["hacker", "owner"])
