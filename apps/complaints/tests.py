"""Refund / dismiss from the dashboard, against a fake Zomato: nothing here can reach the real one."""

from datetime import date
from decimal import Decimal as D
from unittest import mock

import requests
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils.timezone import now
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser, ZomatoOutlet

from . import zomato_actions as za
from .models import Complaint, ComplaintAction

REF = "534119af-1840-48a2-a68d-9a8fe36b1239"
OPTIONS = {"compensationOptions": [{"id": 1, "amount": 110}, {"id": 2, "amount": 165}], "customOption": {"id": 4, "lowerLimit": 15, "upperLimit": "224.06"}}


class Resp:
    def __init__(self, code=200, body=None):
        self.status_code, self.body, self.text = code, body if body is not None else {"status": "success"}, str(body)

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


class FakeZomato:
    def __init__(self, state="OPENED", title="Refund requested; ₹224.06", post=None):
        self.state, self.title, self.posts, self.answer = state, title, [], post or Resp()
        self.headers = {}

    def get(self, url, params=None, timeout=None):
        if url == za.OPTIONS_URL:
            return Resp(body=OPTIONS)
        return Resp(body={"order": {"serviceRecovery": {"customerIssues": [{"referenceId": REF, "issueStatus": {"status": self.state, "title": self.title}}]}}})

    def post(self, url, json=None, timeout=None):
        self.posts.append((url, json))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class ComplaintActionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        client = Client.objects.create(name="C")
        industry, _ = Industry.objects.get_or_create(code="restaurant", defaults={"name": "Restaurant"})
        brand = Brand.objects.create(client=client, name="B", industry=industry)
        z = ZomatoOutlet.objects.create(res_id="22852882", name="Z") if "name" in {f.name for f in ZomatoOutlet._meta.fields} else ZomatoOutlet.objects.create(res_id="22852882")
        outlet = BrandOutlet.objects.create(brand=brand, outlet_name="O", area="A", zomato=z)
        cls.c = Complaint.objects.create(outlet=outlet, platform_id="zomato", external_id="8880734569:1", order_id="8880734569", raised_at=now(),
                                         raw={"referenceId": REF})
        def login(name, role):
            u = get_user_model().objects.create_user(name, password="x")
            ClientUser.objects.create(user=u, client=client, role=role)
            return u
        cls.owner, cls.viewer = login("own", "admin"), login("view", "viewer")

    def run_with(self, fake, kind, live="on", **data):
        with mock.patch.object(za, "_session", return_value=fake), mock.patch.dict("os.environ", {"ZOMATO_COMPLAINT_ACTIONS": live}):
            return za.send(self.c, kind, self.owner, **data)

    def refused(self, fake, kind, **data):
        with self.assertRaises(za.Refused):
            self.run_with(fake, kind, **data)
        self.assertEqual(fake.posts, [])  # a refusal never sends anything

    def test_test_mode_records_the_request_and_sends_nothing(self):
        fake = FakeZomato()
        r = self.run_with(fake, "refund", live="", amount="224.06")
        self.assertEqual((r["status"], fake.posts), ("dry_run", []))
        self.assertEqual(r["payload"], {"id": REF, "has_merchant_opted_refund": 1, "refund_option_id": 1, "amount": 224.06, "percentage": 100, "res_id": "22852882"})
        self.run_with(fake, "refund", amount="224.06")  # a test run never blocks the real one
        self.assertEqual(len(fake.posts), 1)

    def test_open_complaint_only_takes_the_full_requested_amount(self):
        self.refused(FakeZomato(), "refund", amount="100")
        self.refused(FakeZomato(), "refund", amount="999")
        self.refused(FakeZomato(), "refund", amount="abc")

    def test_dismissed_complaint_refund_uses_the_choose_amount_form_within_limits(self):
        dismissed = lambda: FakeZomato("FEEDBACK_SUBMITTED", "Dismissed; Refund of ₹224.06 was requested")
        self.refused(dismissed(), "refund", amount="10")
        self.refused(dismissed(), "refund", amount="225")
        fake = dismissed()
        self.assertEqual(self.run_with(fake, "refund", amount="50")["status"], "sent")
        self.assertEqual(fake.posts, [(za.REFUND_URL, {"id": REF, "tab_id": "8880734569", "amount": 50.0, "refund_type": "SOURCE"})])

    def test_dismiss_sends_the_reason_the_way_the_dashboard_does(self):
        fake = FakeZomato()
        self.run_with(fake, "dismiss", reason=za.OTHER, text="Not valid")
        self.assertEqual(fake.posts, [(za.FEEDBACK_URL, {"order_id": "8880734569", "res_id": "22852882", "category_id": 80010,
                                                          "support_option": "Order related issues", "support_suboption": "Customer complaint",
                                                          "feedback": "negative", "description": "Other reasons - Not valid"})])
        self.refused(FakeZomato(), "dismiss", reason=za.REASONS[0])  # already dismissed from here: not twice
        self.assertRaises(za.Refused, za.dismiss_request, self.c, {"state": "OPENED"}, za.OTHER, "  ")
        self.assertRaises(za.Refused, za.dismiss_request, self.c, {"state": "OPENED"}, "made up", "x")

    def test_closed_complaints_are_refused(self):
        self.refused(FakeZomato("RESOLVED", "Coupon issued"), "refund", amount="224.06")
        self.refused(FakeZomato("RESOLVED", "Coupon issued"), "dismiss", reason=za.REASONS[1])

    def test_money_is_never_sent_twice(self):
        for answer in (Resp(), requests.ReadTimeout(), Resp(502), Resp(200, "<html>")):
            ComplaintAction.objects.all().delete()
            fake = FakeZomato(post=answer)
            self.run_with(fake, "refund", amount="224.06")
            with self.assertRaises(za.Refused):
                self.run_with(fake, "refund", amount="224.06")
            self.assertEqual(len(fake.posts), 1, answer)

    def test_a_request_zomato_surely_rejected_may_be_tried_again(self):
        for answer in (Resp(401), Resp(400), requests.exceptions.ConnectTimeout(), Resp(200, {"status": "failed", "message": "no"})):
            ComplaintAction.objects.all().delete()
            self.assertEqual(self.run_with(FakeZomato(post=answer), "refund", amount="224.06")["status"], "failed")
            self.assertEqual(self.run_with(FakeZomato(), "refund", amount="224.06")["status"], "sent")

    def test_only_people_who_can_edit_the_outlet(self):
        c = APIClient()
        c.force_authenticate(self.viewer)
        with mock.patch.object(za, "_session", side_effect=AssertionError("must not reach Zomato")):
            r = c.post(f"/api/complaints/{self.c.pk}/zomato/action", {"action": "refund", "amount": "224.06"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(APIClient().get(f"/api/complaints/{self.c.pk}/zomato").status_code in (401, 403), True)
        c.force_authenticate(self.owner)
        with mock.patch.object(za, "_session", return_value=FakeZomato()), mock.patch.dict("os.environ", {"ZOMATO_COMPLAINT_ACTIONS": ""}):
            self.assertEqual(c.get(f"/api/complaints/{self.c.pk}/zomato").json()["requested"], 224.06)
            self.assertEqual(c.post(f"/api/complaints/{self.c.pk}/zomato/action", {"action": "refund", "amount": "224.06"}, format="json").json()["status"], "dry_run")
