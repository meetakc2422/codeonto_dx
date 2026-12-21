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
from apps.orders.models import OrderLine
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

    def test_order_id_and_dishes_for_swiggy_and_from_a_complaint(self):
        sw = Review.objects.create(outlet=self.outlet, platform_id="swiggy", external_review_id="9001", rating=4, body="ok", reviewed_at=now(),
                                   raw={"itemsInfo": [{"name": "Burger", "quantity": 2}, {"name": "Fries", "quantity": 1}]})
        Complaint.objects.create(outlet=self.outlet, platform_id="zomato", external_id="c9", order_id="Z77", items="1 x Pizza", raised_at=now(), raw={})
        Review.objects.create(outlet=self.outlet, platform_id="zomato", external_review_id="zr", rating=2, body="bad", reviewed_at=now(), raw={"order_id": "Z77"})
        Review.objects.create(outlet=self.outlet, platform_id="zomato", external_review_id="zh", rating=3, body="hist", reviewed_at=now(), raw={"order_id": "Z88"})
        OrderLine.objects.create(outlet=self.outlet, platform_id="zomato", order_id="Z88", placed_at=now(), order_date=now().date(), item_name="Momos", quantity=2)
        rows = {r[2] + r[6]: r for r in self.get("reviews/xlsx")[1:]}
        self.assertEqual(rows["swiggyok"][10:], ("9001", "2 x Burger, 1 x Fries"))
        self.assertEqual(rows["zomatobad"][10:], ("Z77", "1 x Pizza"))
        self.assertEqual(rows["zomatohist"][10:], ("Z88", "2 x Momos"))  # from the order history

    def test_complaints_follow_the_filters(self):
        self.assertEqual(len(self.get("complaints/xlsx")), 3)
        rows = self.get("complaints/xlsx", issue_type="missing")
        self.assertEqual([r[4] for r in rows[1:]], ["missing"])


class ItemScorecardExport(ExportTests):
    def test_item_scorecard_follows_search_and_dates(self):
        from datetime import date

        from apps.insights.models import ItemSalesDaily

        day = date.today()
        for name, cat in (("Zinger Burger", "Burgers"), ("Fries", "Sides")):
            ItemSalesDaily.objects.create(outlet=self.outlet, platform_id="zomato", item_name=name, category=cat, day=day, quantity=3, unit_price=100, orders=3)
        rows = self.get("items/xlsx", start=day.isoformat(), end=day.isoformat())
        self.assertEqual({r[0] for r in rows[1:]}, {"Zinger Burger", "Fries"})
        self.assertEqual(rows[1][3], 300)  # sales
        only = self.get("items/xlsx", start=day.isoformat(), end=day.isoformat(), q="burg")
        self.assertEqual([r[0] for r in only[1:]], ["Zinger Burger"])


class MenuScoreExport(ExportTests):
    def test_staff_get_every_mapped_outlet_with_its_latest_score(self):
        from datetime import date, timedelta

        from apps.consult.models import ZomatoMenuScore

        ZomatoMenuScore.objects.create(outlet=self.outlet, day=date.today() - timedelta(days=7), score=60, area_top=80, fetched_at=now())
        ZomatoMenuScore.objects.create(outlet=self.outlet, day=date.today(), score=72, area_top=85, fetched_at=now(),
                                       opportunities=[{"slug": "a", "title": "Add photos"}, {"slug": "b", "title": "Add descriptions"}])
        staff = get_user_model().objects.create_user("st", password="x", is_staff=True)
        c = APIClient()
        c.force_authenticate(staff)
        r = c.get("/api/staff/menu-scores/xlsx")
        self.assertEqual(r.status_code, 200)
        rows = list(load_workbook(io.BytesIO(r.content)).active.values)
        self.assertEqual(rows[1][2:8], ("O", "A", "1", 72, 85, 13))
        self.assertEqual(rows[1][8].date(), date.today())
        self.assertEqual(rows[1][10], "Add photos; Add descriptions")
        c.force_authenticate(self.user)  # a client login is refused
        self.assertEqual(c.get("/api/staff/menu-scores/xlsx").status_code, 403)
