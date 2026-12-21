from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser
from apps.reviews.models import Review

from .models import Complaint


class ReviewComplaintLinkTests(TestCase):
    """A review and a complaint about the same order show each other, but only to a client that has both pages."""

    @classmethod
    def setUpTestData(cls):
        cls.client_row = Client.objects.create(name="Drums")
        cls.brand = Brand.objects.create(client=cls.client_row, name="Drums Brand", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Alpha")
        now = timezone.now()
        mk = lambda platform, ext, raw: Review.objects.create(outlet=cls.outlet, platform_id=platform, external_review_id=ext, rating=2, body="Cold food",
                                                             reviewed_at=now, raw=raw)
        cls.zomato_review = mk("zomato", "z1", {"order_id": 8864519341, "review_info": {"rating": 2}})
        cls.swiggy_review = mk("swiggy", "5550001", {"orderID": "5550001"})
        cls.dine_in = mk("zomato", "z2", {"review_info": {"rating": 5}})  # no order id
        cls.other = mk("zomato", "z3", {"order_id": 111, "review_info": {"rating": 4}})
        c = lambda platform, ext, order, **kw: Complaint.objects.create(outlet=cls.outlet, platform_id=platform, external_id=ext, order_id=order, raised_at=now - timedelta(hours=1), **kw)
        cls.zc = c("zomato", "8864519341:1", "8864519341", issue_type="quality", refund_amount=140)
        cls.sc = c("swiggy", "cmp1", "5550001", issue_type="missing_items")
        cls.owner = get_user_model().objects.create_user("owner", password="x")
        ClientUser.objects.create(user=cls.owner, client=cls.client_row, role="admin")
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def get(self, user, path):
        c = APIClient()
        c.force_authenticate(user)
        return c.get(f"/api/brands/{self.brand.id}/{path}", {"limit": 50}).json()

    def test_reviews_carry_the_complaints_on_their_order(self):
        rows = {r["id"]: r for r in self.get(self.staff, "reviews")}
        self.assertEqual([c["issue_type"] for c in rows[self.zomato_review.id]["complaints"]], ["quality"])
        self.assertEqual(rows[self.zomato_review.id]["complaints"][0]["refund_amount"], 140.0)
        self.assertEqual([c["issue_type"] for c in rows[self.swiggy_review.id]["complaints"]], ["missing_items"])
        self.assertEqual(rows[self.dine_in.id]["complaints"], [])  # no order id, so nothing to join on
        self.assertEqual(rows[self.other.id]["complaints"], [])

    def test_complaints_carry_the_review_of_their_order(self):
        rows = {c["id"]: c for c in self.get(self.staff, "complaints")}
        self.assertEqual(rows[self.zc.id]["review"]["id"], self.zomato_review.id)
        self.assertEqual(rows[self.sc.id]["review"]["id"], self.swiggy_review.id)
        self.assertEqual(rows[self.zc.id]["review"]["rating"], 2.0)

    def test_a_client_without_the_complaints_page_gets_no_complaint_details_on_reviews(self):
        self.client_row.hidden_pages = ["tickets"]
        self.client_row.save()
        self.assertTrue(all(r["complaints"] == [] for r in self.get(self.owner, "reviews")))

    def test_a_client_without_the_reviews_page_gets_no_review_on_complaints(self):
        self.client_row.hidden_pages = ["reviews"]
        self.client_row.save()
        rows = self.get(self.owner, "complaints")
        self.assertTrue(rows and all(c["review"] is None for c in rows))

    def test_another_brands_outlet_is_never_joined(self):
        other_brand = Brand.objects.create(client=Client.objects.create(name="Else"), name="Else", industry=Industry.objects.first())
        outlet = BrandOutlet.objects.create(brand=other_brand, outlet_name="Zed")
        Complaint.objects.create(outlet=outlet, platform_id="zomato", external_id="111:1", order_id="111", raised_at=timezone.now())
        rows = {r["id"]: r for r in self.get(self.staff, "reviews")}
        self.assertEqual(rows[self.other.id]["complaints"], [])  # same order id, different client's outlet
