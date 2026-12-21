import tempfile
from datetime import datetime, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.alerts import review_report
from apps.alerts.models import AlertDelivery, ReportLink, ReportOpen
from apps.complaints.models import Complaint
from apps.masters.models import Industry, Platform
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.outlets.models import ZomatoOutlet
from apps.reviews.models import ReplyService, Review, ReviewReply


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

    def test_figures_cover_only_yesterday(self):
        self.review(5, "Tasty food and quick service")
        self.review(5, "Loved the coffee")
        self.review(1, "Food was cold and tasteless", replied=True)
        self.review(4, "")
        self.review(1, "Terrible", day=self.day - timedelta(days=1))  # the day before: left out
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["count"], d["low"], d["high"], d["no_text"]), (4, 1, 3, 1))
        self.assertEqual(d["avg"], 3.75)
        self.assertEqual(d["outlets"][0]["name"], "Dwarka")
        self.assertEqual([a["text"] for a in d["action"]], ["Food was cold and tasteless"])
        self.assertTrue(d["action"][0]["replied"])
        self.assertTrue(d["topics"])
        subject, text, html = review_report.render(d)
        self.assertIn("Greedy's: yesterday's reviews", subject)
        self.assertIn("View the full report", text)
        self.assertIn("View full report", html)
        self.assertIn("Greedy&#x27;s", html)  # escaped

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

    def test_each_app_has_its_own_line_in_the_email_and_the_pdf(self):
        self.review(5, "Great")
        self.review(2, "Cold")
        swiggy = Review.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="swiggy"), external_review_id="sw1", rating=4,
                                       reviewed_at=datetime.combine(self.day, datetime.min.time(), tzinfo=review_report.IST) + timedelta(hours=15))
        self.complaint()
        d = review_report.build(self.brand, self.day)
        self.assertEqual(d["apps"], [{"name": "Zomato", "count": 2, "avg": 3.5, "low": 1, "complaints": 1},
                                     {"name": "Swiggy", "count": 1, "avg": 4.0, "low": 0, "complaints": 0}])
        html = review_report.render({**d, "link": "https://x.test/r/abc"})[2]
        for part in ("By app", "Zomato", "Swiggy", "3.5★"):
            self.assertIn(part, html)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))
        swiggy.delete()

    def test_a_big_client_gets_a_short_scorecard(self):
        platforms = [Platform.objects.get(pk="zomato"), Platform.objects.get(pk="swiggy")]
        when = datetime.combine(self.day, datetime.min.time(), tzinfo=review_report.IST) + timedelta(hours=13)
        for i in range(60):
            o = BrandOutlet.objects.create(brand=self.brand, outlet_name=f"Outlet {i}", area=f"Area {i}", city="Delhi")
            Review.objects.create(outlet=o, platform=platforms[i % 2], external_review_id=f"big{i}", rating=1 if i < 15 else 5, body="x", reviewed_at=when)
        d = review_report.build(self.brand, self.day)
        self.assertEqual(len(d["scorecard"]), review_report.MAX_SCORE)
        self.assertEqual(d["scorecard_more"], 3)  # 15 outlets with a 1-star review, 12 shown
        self.assertEqual(d["scorecard_good"], {"outlets": 45, "reviews": 45, "avg": 5.0})
        self.assertTrue(all(o["status"] != "Good" for o in d["scorecard"]))
        self.assertIn(d["scorecard"][0]["apps"], ("Zomato 1", "Swiggy 1"))
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_the_week_says_what_customers_praised_and_complained_about(self):
        self.review(5, "Tasty food and quick service")
        self.review(5, "Loved the taste", day=self.day - timedelta(days=3))
        self.review(1, "Food was cold and the packing was bad")
        self.review(2, "Cold again", day=self.day - timedelta(days=5))
        self.review(1, "Cold food", day=self.day - timedelta(days=9))  # more than 7 days ago: left out
        self.complaint()
        w = review_report.build(self.brand, self.day)["week"]
        self.assertEqual(w["reviews"], 4)
        self.assertEqual(w["praised"][0], {"name": "Taste", "count": 2, "top": None})
        self.assertEqual(w["criticised"][0], {"name": "Cold food", "count": 2, "top": None})
        self.assertIn({"name": "Packaging", "count": 1, "top": None}, w["criticised"])
        self.assertEqual((w["complaints"], w["complaint_types"]), (1, [{"name": "Missing items", "count": 1, "top": None}]))
        d = review_report.build(self.brand, self.day)
        html = review_report.render({**d, "link": "https://x.test/r/abc"})[2]
        for part in ("last 7 days", "Praised:", "Tasty food and quick service", "Complained about:", "Food was cold and the packing was bad", "Complaints raised:"):
            self.assertIn(part, html)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_a_quiet_week_quotes_the_customers_and_an_illness_is_flagged_first(self):
        self.review(5, "good food, good ambience")
        self.review(5, "")  # rating only: nothing to quote
        self.review(1, "your food made the person sick and made the person vomit", day=self.day - timedelta(days=6))
        self.review(1, "I am sick of waiting, always late", day=self.day - timedelta(days=2))
        self.review(2, "Found a hair in the burger", day=self.day - timedelta(days=1))
        w = review_report.build(self.brand, self.day)["week"]
        self.assertTrue(w["small"])
        q = w["quotes"]
        self.assertEqual([x["text"] for x in q["safety"]], ["Found a hair in the burger", "your food made the person sick and made the person vomit"])
        self.assertEqual([x["text"] for x in q["complained"]], ["I am sick of waiting, always late"])
        self.assertEqual([x["text"] for x in q["praised"]], ["good food, good ambience"])
        self.assertEqual(q["safety"][1]["day"], (self.day - timedelta(days=6)).strftime("%-d %b"))
        d = review_report.build(self.brand, self.day)
        html = review_report.render({**d, "link": "https://x.test/r/abc"})[2]
        for part in ("Food safety, 2 in 7 days:", "Found a hair in the burger", "good food, good ambience"):
            self.assertIn(part, html)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_a_busy_week_keeps_the_counts_but_still_quotes_an_illness(self):
        for i in range(16):
            self.review(5, "Tasty food", day=self.day - timedelta(days=i % 7))
        self.review(1, "My kid had a stomach ache and vomited after this")
        d = review_report.build(self.brand, self.day)
        self.assertFalse(d["week"]["small"])
        self.assertEqual(len(d["week"]["quotes"]["safety"]), 1)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_a_big_week_names_the_worst_outlet_and_counts_every_illness_review(self):
        from apps.outlets.models import BrandOutlet
        others = [BrandOutlet.objects.create(brand=self.brand, outlet_name=f"Shop {i}", area=f"Area {i}", city="Delhi") for i in range(4)]
        for i in range(20):
            self.review(5, "Tasty food")
        for o in others[:2]:
            for _ in range(3):
                Review.objects.create(outlet=o, platform=Platform.objects.get(pk="zomato"), external_review_id=f"c{o.pk}{_}", rating=2, body="Food was cold", reviewed_at=self.review(5, "x").reviewed_at)
        for o in others:
            Review.objects.create(outlet=o, platform=Platform.objects.get(pk="swiggy"), external_review_id=f"s{o.pk}", rating=1, body="I vomited after eating", reviewed_at=self.review(5, "y").reviewed_at)
        w = review_report.build(self.brand, self.day)["week"]
        self.assertFalse(w["small"])
        self.assertEqual((w["safety_count"], len(w["quotes"]["safety"]), len(w["safety_outlets"])), (4, 3, 4))
        cold = next(x for x in w["criticised"] if x["name"] == "Cold food")
        self.assertEqual(cold["count"], 6)
        self.assertEqual(cold["top"]["count"], 3)
        pdf = review_report.build_review_pdf(review_report.build(self.brand, self.day))
        self.assertTrue(pdf.startswith(b"%PDF"))

    def test_the_email_is_short_and_links_to_the_full_report(self):
        self.review(1, "Awful meal")
        self.complaint()
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["complaints"], d["refunds"], d["low_unreplied"]), (1, 120, 1))
        self.assertEqual(d["scorecard"][0], {"name": "Dwarka", "reviews": 1, "avg": 1.0, "low": 1, "complaints": 1, "status": "Act today", "apps": "Zomato 1 + 1 complaint"})
        subject, _text, html = review_report.render({**d, "link": "https://x.test/r/abc"})
        self.assertIn("1 complaint)", subject)
        for part in ("Needs you today", "COMPLAINTS", "View full report", "https://x.test/r/abc"):
            self.assertIn(part, html)
        for part in ("Naan", "Last 7 days"):  # those are in the report, not the mail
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

    def reply_to(self, review, body="Sorry, we will fix it"):
        sent_at = review.reviewed_at + timedelta(hours=2)
        return ReviewReply.objects.create(review=review, body=body, source="ai", status="published", published_at=sent_at)

    def test_replies_are_shown_only_for_outlets_on_the_reply_service(self):
        self.outlet.zomato = ZomatoOutlet.objects.create(res_id="555", name="Greedy's", client=self.client_row)
        self.outlet.save()
        self.reply_to(self.review(1, "Cold food", replied=True))
        self.review(5, "Lovely")
        self.assertIsNone(review_report.build(self.brand, self.day)["replies"])  # not paying for replies
        ReplyService.objects.create(platform="zomato", res_id="555")
        d = review_report.build(self.brand, self.day)
        r = d["replies"]
        self.assertEqual((r["sent"], r["low"], r["open"], r["speed"]), (1, 1, 1, "about 2 hours"))
        _subject, text, html = review_report.render(d)
        self.assertIn("1 reply we sent for you", html)
        self.assertNotIn("Sorry, we will fix it", html)  # the reply itself is in the report
        self.assertIn("We sent 1 replies for you", text)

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
