import tempfile
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.metrics.report import keep_shared_pdf
from apps.outlets.models import Brand, Client

from . import opens
from .models import ReportLink, ReportOpen

User = get_user_model()
PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari/604.1"


@override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp(), SITE_URL="https://app.example.test")
class ReportOpens(TestCase):
    def setUp(self):
        self.brand = Brand.objects.create(client=Client.objects.create(name="Acme"), name="Tandoor", industry=Industry.objects.first())
        self.path = keep_shared_pdf(b"%PDF-1.4", "r.pdf")["path"]
        opens.note_link(self.path, self.brand.id, ReportLink.DAILY, sent_to="919999999999")
        self.staff = User.objects.create_user("s", password="x", is_staff=True)

    def get(self, agent=PHONE, path=None, **extra):
        return self.client.get(path or self.path, HTTP_USER_AGENT=agent, **extra)

    def test_an_open_records_the_address_nginx_added(self):
        self.assertEqual(self.get(HTTP_X_FORWARDED_FOR="1.1.1.1, 49.36.1.2").status_code, 200)
        v = ReportOpen.objects.get()
        self.assertEqual((v.ip, v.automatic, v.staff), ("49.36.1.2", False, False))

    def test_previews_and_staff_are_kept_but_not_counted(self):
        self.get("WhatsApp/2.23.20.0 A")
        self.client.force_login(self.staff)
        self.get()
        self.client.logout()
        api = APIClient()
        api.force_login(self.staff)
        link = api.get("/api/staff/report-opens").json()["links"][0]
        self.assertEqual((link["opens"], link["ignored"]), (0, 2))

    def test_the_review_email_button_is_noted_and_goes_to_reviews(self):
        opens.note_link("/go/abcdefghijklmnopqrstuv", self.brand.id, ReportLink.REVIEWS, "a@b.c")
        r = self.get(path="/go/abcdefghijklmnopqrstuv")
        self.assertEqual((r.status_code, r["Location"]), (302, "https://app.example.test/#/reviews"))
        self.assertEqual(ReportOpen.objects.count(), 1)
        self.assertEqual(self.client.get("/go/not-a-real-code").status_code, 404)

    def test_old_addresses_are_removed(self):
        self.get(REMOTE_ADDR="49.36.1.2")
        ReportOpen.objects.update(opened_at=timezone.now() - timedelta(days=91))
        opens.forget_old_ips()
        self.assertIsNone(ReportOpen.objects.get().ip)

    def test_clients_cannot_see_it(self):
        api = APIClient()
        api.force_login(User.objects.create_user("o", password="x"))
        self.assertEqual(api.get("/api/staff/report-opens").status_code, 403)
