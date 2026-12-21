import tempfile
from datetime import datetime, timedelta

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.alerts import review_dishes, review_report
from apps.alerts.models import AlertDelivery, ReportLink, ReportOpen
from apps.complaints.models import Complaint
from apps.orders.models import OrderLine
from apps.masters.models import Industry, Platform
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.reviews.models import Review, ReviewReply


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
        self.assertEqual(d["low"], 1)
        subject, text, html = review_report.render(d)
        self.assertIn("Greedy's: 1 bad review,", subject)
        self.assertIn("Open the report", text)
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

    def test_a_zomato_review_uses_what_was_ordered(self):
        r = self.review(1, "Extra spicy tenders were not marinated")
        r.raw = {"order_id": 555}
        r.save(update_fields=["raw"])
        for name in ("Hot & Spicy Tenders", "Peri Peri Fries"):
            OrderLine.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="zomato"), order_id="555", item_name=name,
                                     placed_at=r.reviewed_at, order_date=self.day)
        d = review_report.build(self.brand, self.day)
        self.assertEqual([x["name"] for x in d["dishes"]], ["Hot & Spicy Tenders"])
        self.assertEqual(d["wrote"][0]["dishes"], "Hot & Spicy Tenders")
        self.assertEqual(d["wrote"][0]["order"], f"Zomato order 555 · {self.day.day} {self.day:%b} · Ordered: 1 × Hot & Spicy Tenders, 1 × Peri Peri Fries")
        self.assertIn("Zomato order 555", review_report.render(d)[2])

    def test_our_reply_is_shown_under_the_review_and_nothing_is_suggested(self):
        r = self.review(1, "The burger patty was raw inside", replied=True)
        ReviewReply.objects.create(review=r, body="We are sorry about this", source="ai", status="published", published_at=r.reviewed_at + timedelta(hours=1))
        d = review_report.build(self.brand, self.day)
        self.assertEqual(d["wrote"][0]["reply"], {"by": "We replied on Zomato", "text": "We are sorry about this"})
        html = review_report.render(d)[2]
        self.assertIn("We are sorry about this", html)
        self.assertNotIn("Suggested", html)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_complaint_items_become_dish_names(self):
        for items, names in (("1 x Coke, 2 x Peri Peri Fries", ["Coke", "Peri Peri Fries"]),
                             ("Cold food | Har Gow | Cold food | Truffle Sumai", ["Har Gow", "Truffle Sumai"]),
                             ("1 x Pad Thai (Pad Thai) with Addons: Add Chicken", ["Pad Thai"]),
                             ("Addons: Garlic Bread in 1 x Avocado Toast", ["Avocado Toast (add-on or side)"]),
                             ("", [])):
            self.assertEqual(review_dishes.complaint_dishes(items), names, items)

    def test_an_action_names_the_outlet_the_fault_the_dish_and_the_customers_words(self):
        self.order(1, "The momos were completely cold", ["Momos"])
        self.order(2, "Cold food again today", ["Momos"], day=self.day - timedelta(days=5))
        self.order(1, "Cold and old, very bad", ["Momos"], day=self.day - timedelta(days=9))  # before this week: not counted
        d = review_report.build(self.brand, self.day)
        self.assertEqual(d["actions"], [{"outlet": "Dwarka", "title": "Food arriving cold", "dish": "Momos: in 2 of 2 reports", "quote_dish": "", "fact": "This week: 2 bad reviews",  # too little history to say "usually"
                                         "quote": "The momos were completely cold", "order": f"Zomato · {self.day.day} {self.day:%b} · Ordered: 1 × Momos", "reply": None}])
        self.assertEqual([(o["name"], o["reviews"], o["complaints"], o["change"]) for o in d["outlets"]], [("Dwarka", 2, 0, None)])
        self.assertEqual(d["dishes"], [{"name": "Momos", "reviews": 2, "complaints": 0, "note": "food arriving cold: 2 · most at Dwarka: 2"}])
        self.assertIn("Food complained about", review_report.render(d)[2])
        self.assertEqual(d["wrote"], [])  # yesterday's one review is already quoted in the action
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_usual_figures_need_history_and_say_what_got_worse_and_better(self):
        for days in range(1, 29):  # three weeks of packing trouble, then none; a bad review a day
            self.review(1, "The box was leaking everywhere" if days >= 7 else "Very bad", day=self.day - timedelta(days=days))
        for _ in range(5):
            self.review(1, "My food was stone cold")
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["figures"][0]["value"], d["figures"][0]["usual"], d["figures"][0]["change"]), ("5", "1", 1))
        self.assertEqual(d["headline"], "A worse day than usual, with 1 thing to fix.")
        self.assertEqual(d["actions"][0]["fact"], "This week: 5 bad reviews · usually 0")
        self.assertEqual(d["better"], "Packaging failing at Dwarka fell from 7 a week to 0.")
        html = review_report.render(d)[2]
        for part in ("usual 1", "Needs action today", "Getting better"):
            self.assertIn(part, html)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def complaint(self, n=1):
        when = datetime.combine(self.day, datetime.min.time(), tzinfo=review_report.IST) + timedelta(hours=14)
        return Complaint.objects.create(outlet=self.outlet, platform=Platform.objects.get(pk="zomato"), external_id=f"o{n}:1", order_id=f"o{n}",
                                        issue_type="missing_items", issue_detail="Naan <missing>", refund_amount=120, raised_at=when)

    def test_yesterdays_bad_reviews_are_quoted_and_counted_apart_from_complaints(self):
        self.review(2, "The burger patty was raw inside")
        self.complaint()
        d = review_report.build(self.brand, self.day)
        self.assertEqual([(w["text"], w["stars"], w["outlet"]) for w in d["wrote"]], [("The burger patty was raw inside", 2, "Dwarka")])
        self.assertEqual((d["outlets"][0]["reviews"], d["outlets"][0]["complaints"]), (1, 1))
        html = review_report.render(d)[2]
        for part in ("What customers wrote yesterday", "The burger patty was raw inside"):
            self.assertIn(part, html)
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_unsafe_food_is_flagged_and_comes_first(self):
        self.review(1, "your food made the person sick and made the person vomit", day=self.day - timedelta(days=6))
        self.review(2, "Found a hair in the burger")
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["unsafe"], d["unsafe_at"], d["actions"][0]["title"]), (2, "Dwarka", "Food reported unsafe"))
        self.assertIn("Unsafe food reported 2 times in 7 days", review_report.render(d)[2])
        self.assertTrue(review_report.build_review_pdf(d).startswith(b"%PDF"))

    def test_the_email_is_short_and_links_to_the_full_report(self):
        self.review(1, "Awful meal")
        self.complaint()
        d = review_report.build(self.brand, self.day)
        self.assertEqual((d["complaints"], d["refunds"]), (1, 120))
        subject, _text, html = review_report.render({**d, "link": "https://x.test/r/abc"})
        self.assertIn("1 bad review and 1 complaint", subject)
        for part in ("Complaints", "Open the report", "https://x.test/r/abc"):
            self.assertIn(part, html)
        self.assertEqual([w["text"] for w in d["wrote"]], [])  # "Awful meal" is too short to quote
        for part in ("Naan",):  # the complaint's text stays in the dashboard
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

    def test_a_day_with_nothing_negative_is_not_sent(self):
        self.review(5, "Great")
        self.review(1, "Cold", day=self.day - timedelta(days=2))  # an earlier day's trouble alone sends nothing
        self.assertIsNone(review_report.build(self.brand, self.day))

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
