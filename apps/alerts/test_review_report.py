import tempfile
from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.alerts import review_dishes, review_report
from apps.alerts.models import AlertDelivery, ReportLink, ReportOpen
from apps.complaints.models import Complaint
from apps.masters.models import Industry, Platform
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.reviews.models import Review


@override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp())
class ReviewReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_row = Client.objects.create(name="C", contact_email="owner@example.com", review_report=True)
        cls.brand = Brand.objects.create(client=cls.client_row, name="Greedy's", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Greedy's Dwarka", area="Dwarka", city="Delhi")

    def setUp(self):
        self.now = datetime.now(review_report.IST).replace(hour=10, minute=15)
        self.day = self.now.date() - timedelta(days=1)

    def review(self, rating, body, hour=13, day=None, replied=False, n=[0]):
        n[0] += 1
        when = datetime.combine(day or self.day, datetime.min.time(), tzinfo=review_report.IST) + timedelta(hours=hour)
        return Review.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="zomato"), external_review_id=str(n[0]), author_name="Asha",
                                     rating=rating, body=body, reviewed_at=when, reply_status="replied" if replied else "pending")

    def test_only_yesterdays_low_reviews_are_listed(self):
        self.review(5, "Tasty food and quick service")
        self.review(3, "Average")
        self.review(1, "Food was cold and tasteless", replied=True)
        self.review(1, "Terrible", day=self.day - timedelta(days=1))  # the day before: not listed
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["low"], d["low_unreplied"]), (1, 0))
        self.assertEqual([a["text"] for a in d["action"]], ["Food was cold and tasteless"])
        subject, text, html = review_report.render(d)
        self.assertIn("Greedy's: 1 low review,", subject)
        self.assertIn("View the full report", text)
        self.assertIn("Greedy&#x27;s", html)  # escaped
        for part in ("Tasty food", "Praised"):
            self.assertNotIn(part, html)

    def order(self, rating, body, items, day=None):
        r = self.review(rating, body, day=day)
        r.raw = {"itemsInfo": [{"name": n} for n in items]}
        r.save(update_fields=["raw"])
        return r

    def test_a_dish_is_named_only_when_it_is_clear(self):
        def dishes(body, items, raw=None):
            return review_dishes.review_dishes(Review(body=body, raw=raw or {"itemsInfo": [{"name": n} for n in items]}), ["Paneer Tikka", "Chicken Burger"])[0]
        order = ["Classic Chicken Burger", "Peri Peri Fries"]
        self.assertEqual(dishes("Fries were soggy", order), ["Peri Peri Fries"])
        self.assertEqual(dishes("Very bad", order), [])  # two dishes, neither named
        self.assertEqual(dishes("chicken was raw", ["Chicken Wings", "Chicken Burger"]), [])  # could be either
        self.assertEqual(dishes("", ["Cold Coffee"]), ["Cold Coffee"])  # the only dish ordered
        self.assertEqual(dishes("rider was rude and late", ["Cold Coffee"]), [])  # not about the food
        self.assertEqual(dishes("the paneer tikka was stale", []), ["Paneer Tikka"])
        self.assertEqual(dishes("stale", [], {"dish_feedbacks": [{"title": "Momos", "rating": "1"}, {"title": "Coke", "rating": "5"}]}), ["Momos"])

    def test_complaint_items_become_dish_names(self):
        for items, names in (("1 x Coke, 2 x Peri Peri Fries", ["Coke", "Peri Peri Fries"]),
                             ("Cold food | Har Gow | Cold food | Truffle Sumai", ["Har Gow", "Truffle Sumai"]),
                             ("1 x Pad Thai (Pad Thai) with Addons: Add Chicken", ["Pad Thai"]),
                             ("Addons: Garlic Bread in 1 x Avocado Toast", ["Avocado Toast (add-on or side)"]),
                             ("", [])):
            self.assertEqual(review_dishes.complaint_dishes(items), names, items)

    def test_dishes_are_counted_over_seven_days(self):
        self.order(1, "Cold", ["Momos"])
        self.order(2, "Stale", ["Momos"], day=self.day - timedelta(days=5))
        self.order(1, "Bad", ["Momos"], day=self.day - timedelta(days=9))  # too old
        self.order(1, "Bad", ["Momos", "Coke"])  # which one: not said
        c = self.complaint()
        c.items = "1 x Momos"
        c.save(update_fields=["items"])
        d = review_report.build(self.brand, self.day)
        self.assertEqual(d["dishes"], [{"name": "Momos", "complaints": 1, "reviews": 2, "outlets": ["Dwarka"]}])
        self.assertEqual((d["unnamed_reviews"], d["unnamed_complaints"]), (1, 0))
        self.assertEqual(sorted((a["dishes"], a["ordered"]) for a in d["action"]), [("", "Momos, Coke"), ("Momos", "")])
        self.assertIn("1 complaint, 2 low reviews", review_report.render(d)[2])
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def complaint(self, n=1):
        when = datetime.combine(self.day, datetime.min.time(), tzinfo=review_report.IST) + timedelta(hours=14)
        return Complaint.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="zomato"), external_id=f"o{n}:1", order_id=f"o{n}",
                                        issue_type="missing_items", issue_detail="Naan <missing>", refund_amount=120, raised_at=when)

    def test_still_open_complaints_of_the_last_seven_days(self):
        def make(key, days_before, **extra):
            when = datetime.combine(self.day - timedelta(days=days_before), datetime.min.time(), tzinfo=review_report.IST) + timedelta(hours=14)
            return Complaint.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="zomato"), external_id=key, order_id=key,
                                            issue_type="missing_items", raised_at=when, **{"platform_status": "OPENED", **extra})
        later = self.now + timedelta(days=30)
        make("yesterday", 0, expires_at=later)
        make("answerable", 3, expires_at=later)
        make("late", 6, expires_at=self.now - timedelta(days=60))
        make("too-old", 7)
        make("closed", 1, platform_status="RESOLVED")
        make("answered", 1, platform_status="FEEDBACK_SUBMITTED")
        make("ours", 1, status="resolved")
        make("swiggy-done", 1, platform_resolved_at=self.now)
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["open_count"], d["open_late"], d["open_above"]), (3, 1, 1))  # "yesterday" is in the table above
        self.assertEqual([x["order"] for x in d["open_list"]], ["answerable", "late"])
        with patch.object(review_report, "MAX_ACTION", 0):  # not shown above, so listed with the open ones
            self.assertEqual([x["order"] for x in review_report.build(self.brand, self.day)["open_list"]], ["yesterday", "answerable", "late"])
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))
        self.assertIn("3 complaints still open", review_report.render(d)[2])

    def test_an_illness_is_flagged_first(self):
        self.review(1, "your food made the person sick and made the person vomit", day=self.day - timedelta(days=6))
        self.review(1, "I am sick of waiting, always late")
        self.review(2, "Found a hair in the burger", day=self.day - timedelta(days=1))
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["safety_count"], [q["text"] for q in d["safety"]]),
                         (2, ["Found a hair in the burger", "your food made the person sick and made the person vomit"]))
        self.assertIn("Food safety, 2 in 7 days:", review_report.render(d)[2])
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_the_email_is_short_and_links_to_the_full_report(self):
        self.review(1, "Awful meal")
        self.complaint()
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["complaints"], d["refunds"], d["low_unreplied"]), (1, 120, 1))
        subject, _text, html = review_report.render({**d, "link": "https://x.test/r/abc"})
        self.assertIn("1 low review and 1 complaint", subject)
        for part in ("COMPLAINTS", "View full report", "https://x.test/r/abc"):
            self.assertIn(part, html)
        for part in ("Naan", "Awful meal"):  # those are in the report, not the mail
            self.assertNotIn(part, html)

    def test_each_person_gets_their_own_link_to_the_pdf_and_is_sent_once(self):
        self.review(2, "Cold")
        Client.objects.filter(pk=self.client_row.pk).update(report_emails="a@example.com, b@example.com")
        review_report.run(now=self.now)
        review_report.run(now=self.now.replace(hour=11))
        self.assertEqual([m.to for m in mail.outbox], [["a@example.com"], ["b@example.com"]])
        self.assertEqual(mail.outbox[0].attachments, [])
        links = {x.sent_to: x.token for x in ReportLink.objects.all()}
        self.assertEqual(sorted(links), ["a@example.com", "b@example.com"])
        self.assertNotEqual(links["a@example.com"], links["b@example.com"])
        self.assertIn(f"/r/{links['a@example.com']}", mail.outbox[0].body)
        got = self.client.get(f"/r/{links['b@example.com']}", HTTP_USER_AGENT="Mozilla/5.0 (iPhone) Safari/604.1")
        self.assertTrue(b"".join(got.streaming_content).startswith(b"%PDF"))
        self.assertEqual([o.link.sent_to for o in ReportOpen.objects.all()], ["b@example.com"])

    def test_a_day_with_only_complaints_is_still_sent(self):
        self.complaint()
        review_report.run(now=self.now)
        self.assertEqual(len(mail.outbox), 1)

    def test_a_day_with_nothing_negative_is_not_sent_but_an_open_complaint_is(self):
        self.review(5, "Great")
        self.assertIsNone(review_report.build(self.brand, self.day))
        when = datetime.combine(self.day - timedelta(days=2), datetime.min.time(), tzinfo=review_report.IST)
        Complaint.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="zomato"), external_id="old", order_id="old", raised_at=when, platform_status="OPENED")
        self.assertIn("1 complaint still open", review_report.render(review_report.build(self.brand, self.day))[0])

    def test_staff_can_save_several_addresses_and_a_bad_one_is_refused(self):
        api = APIClient()
        api.force_login(get_user_model().objects.create_user("s", password="x", is_staff=True))
        url = f"/api/staff/clients/{self.client_row.pk}"
        self.assertEqual(api.patch(url, {"report_emails": "A@x.com; b@y.com, a@x.com"}, format="json").json()["report_emails"], "a@x.com, b@y.com")
        bad = api.patch(url, {"report_emails": "a@x.com, nope"}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertIn("nope", str(bad.json()))

    def test_sends_once_from_ten_and_logs_it(self):
        self.review(2, "Paneer was rubbery")
        self.assertEqual(review_report.run(now=self.now.replace(hour=9)), [])
        review_report.run(now=self.now)
        review_report.run(now=self.now.replace(hour=11))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["owner@example.com"])
        self.assertEqual(AlertDelivery.objects.get(kind="review_report").status, "sent")

    def test_no_reviews_no_email(self):
        review_report.run(now=self.now)
        review_report.run(now=self.now.replace(hour=12))
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(AlertDelivery.objects.get(kind="review_report").status, "empty")

    def test_not_sent_when_off_without_email_or_reviews_page_hidden(self):
        self.review(5, "Great")
        Client.objects.filter(pk=self.client_row.pk).update(review_report=False)
        review_report.run(now=self.now)
        Client.objects.filter(pk=self.client_row.pk).update(review_report=True, contact_email="")
        review_report.run(now=self.now)
        Client.objects.filter(pk=self.client_row.pk).update(contact_email="owner@example.com", hidden_pages=["reviews"])
        review_report.run(now=self.now)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(AlertDelivery.objects.filter(kind="review_report").exists())
