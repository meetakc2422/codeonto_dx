from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry, Platform
from apps.outlets.models import Brand, BrandOutlet, Client

from .models import Review, ReviewReply

User = get_user_model()


class GoogleReplyTests(TestCase):
    """A reply to a Google review is queued here and posted by the collector (never by this server)."""

    def setUp(self):
        client = Client.objects.create(name="Acme")
        industry = Industry.objects.first() or Industry.objects.create(code="restaurant", name="Restaurants")
        self.brand = Brand.objects.create(client=client, name="Acme Burgers", industry=industry)
        self.outlet = BrandOutlet.objects.create(brand=self.brand, outlet_name="Main")
        self.api = APIClient()
        self.api.force_login(User.objects.create_user("staff", password="x", is_staff=True))

    def review(self, platform="google", ext="g1"):
        return Review.objects.create(outlet=self.outlet, platform=Platform.objects.get(code=platform), external_review_id=ext,
                                     body="Lovely", rating=5, reviewed_at=timezone.now())

    def reply(self, review, **extra):
        return self.api.post(f"/api/reviews/{review.pk}/replies", {"body": "Thank you!", **extra}, format="json")

    def test_send_queues_the_reply_for_the_collector(self):
        review = self.review()
        resp = self.reply(review, send=True)
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(resp.json()["queued"])
        self.assertFalse(resp.json()["sent"])
        self.assertEqual(ReviewReply.objects.get(review=review).status, "approved")

    def test_a_google_review_that_already_has_a_reply_is_refused(self):
        review = self.review()
        self.assertEqual(self.reply(review, send=True).status_code, 201)
        self.assertEqual(self.reply(review, send=True).status_code, 409)

    def test_a_draft_is_saved_without_queueing(self):
        review = self.review()
        self.assertEqual(self.reply(review).status_code, 201)
        self.assertEqual(ReviewReply.objects.get(review=review).status, "draft")

    def test_other_platforms_still_cannot_be_sent_from_here(self):
        self.assertEqual(self.reply(self.review("swiggy", "s1"), send=True).status_code, 400)

    def test_the_review_list_offers_sending_for_unreplied_google_reviews(self):
        self.review()
        rows = self.api.get(f"/api/brands/{self.brand.pk}/reviews").json()
        rows = rows["results"] if isinstance(rows, dict) and "results" in rows else rows
        self.assertEqual(rows[0]["send_mode"], "manual")
