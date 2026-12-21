"""The Excel downloads on the Reviews and Complaints pages: the same filters as the lists, every row, no paging."""

import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils.timezone import now
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.complaints.models import Complaint
from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser, ZomatoOutlet

from .models import Review


class ExportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        client = Client.objects.create(name="C")
        industry, _ = Industry.objects.get_or_create(code="restaurant", defaults={"name": "Restaurant"})
        cls.brand = Brand.objects.create(client=client, name="B", industry=industry)
        z = ZomatoOutlet.objects.create(res_id="1")
        cls.outlet = BrandOutlet.objects.create(brand=cls.brand, outlet_name="O", area="A", zomato=z)
        for i, rating in enumerate([5, 5, 1]):
            Review.objects.create(outlet=cls.outlet, platform_id="zomato", external_review_id=f"r{i}", author_name=f"A{i}", rating=rating,
                                  body=f"text {i}", reviewed_at=now() - timedelta(hours=i))
        for i, issue in enumerate(["quality", "missing"]):
            Complaint.objects.create(outlet=cls.outlet, platform_id="zomato", external_id=f"c{i}", order_id=f"o{i}", issue_type=issue,
                                     raised_at=now() - timedelta(hours=i), raw={})
        u = get_user_model().objects.create_user("own", password="x")
        ClientUser.objects.create(user=u, client=client, role="admin")
        cls.user = u

    def get(self, path, **params):
        c = APIClient()
        c.force_authenticate(self.user)
        r = c.get(f"/api/brands/{self.brand.id}/{path}", params)
        self.assertEqual(r.status_code, 200, getattr(r, "content", b"")[:300])
        return list(load_workbook(io.BytesIO(r.content)).active.values)

    def test_reviews_follow_the_filters(self):
        self.assertEqual(len(self.get("reviews/xlsx")), 4)  # header + 3
        rows = self.get("reviews/xlsx", rating="pos")
        self.assertEqual([r[4] for r in rows[1:]], [5, 5])
        self.assertEqual(len(self.get("reviews/xlsx", q="text 2")), 2)

    def test_complaints_follow_the_filters(self):
        self.assertEqual(len(self.get("complaints/xlsx")), 3)
        rows = self.get("complaints/xlsx", issue_type="missing")
        self.assertEqual([r[4] for r in rows[1:]], ["missing"])
