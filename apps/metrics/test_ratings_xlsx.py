import io
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.metrics.ratings_xlsx import ratings_table
from apps.outlets.models import Brand, BrandOutlet, Client


class RatingsSideBySideTests(TestCase):
    """Each outlet's Zomato and Swiggy rating on one row: the latest in the dates picked, the change over them, weighted totals."""

    @classmethod
    def setUpTestData(cls):
        cls.brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Rating Brand", industry=Industry.objects.first())
        cls.a = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Alpha", city="Delhi")
        cls.b = BrandOutlet.objects.create(brand=cls.brand, outlet_name="Beta", city="Delhi")
        put = lambda o, p, code, day, v: MetricDaily.objects.create(outlet=o, platform_id=p, kpi=Kpi.objects.get(code=code), metric_date=date(2026, 11, day), value=v)
        put(cls.a, "zomato", "listing_rating", 1, 4.0)
        put(cls.a, "zomato", "listing_rating", 10, 4.2)
        put(cls.a, "zomato", "rating_count", 10, 300)
        put(cls.a, "zomato", "total_reviews", 10, 80)
        put(cls.a, "swiggy", "listing_rating", 10, 4.5)
        put(cls.a, "swiggy", "rating_count", 10, 100)
        put(cls.a, "swiggy", "weekly_rating", 10, 4.4)
        put(cls.b, "zomato", "listing_rating", 10, 3.8)
        put(cls.b, "zomato", "rating_count", 10, 100)
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def test_latest_change_and_weighted_figures(self):
        d = ratings_table(self.staff, self.brand, date(2026, 11, 1), date(2026, 11, 30))
        a, b = d["rows"]
        self.assertEqual((a["zomato_rating"], a["zomato_count"], a["zomato_reviews"], a["zomato_change"]), (4.2, 300, 80, 0.2))
        self.assertEqual((a["swiggy_rating"], a["swiggy_week_rating"], a["swiggy_change"]), (4.5, 4.4, 0.0))
        self.assertEqual(a["combined_rating"], 4.28)  # (4.2*300 + 4.5*100) / 400
        self.assertEqual(a["as_of"], date(2026, 11, 10))
        self.assertIsNone(b["swiggy_rating"])
        self.assertEqual(d["total"]["zomato_rating"], 4.1)  # (4.2*300 + 3.8*100) / 400
        self.assertEqual(d["total"]["zomato_count"], 400)

    def test_one_day_shows_that_days_ratings(self):
        a = ratings_table(self.staff, self.brand, date(2026, 11, 1), date(2026, 11, 1))["rows"][0]
        self.assertEqual((a["zomato_rating"], a["zomato_change"], a["swiggy_rating"]), (4.0, 0.0, None))

    def test_the_download_is_a_sheet_with_one_row_per_outlet(self):
        c = APIClient()
        c.force_authenticate(self.staff)
        res = c.get(f"/api/brands/{self.brand.id}/ratings/xlsx", {"start": "2026-11-01", "end": "2026-11-30"})
        self.assertEqual(res.status_code, 200)
        ws = load_workbook(io.BytesIO(res.content))["Ratings"]
        self.assertEqual(ws["A4"].value, "Outlet")
        self.assertEqual([ws.cell(row=r, column=5).value for r in (5, 6, 7)], [4.2, 3.8, 4.1])
        self.assertEqual(ws["A7"].value, "All outlets")
        days = load_workbook(io.BytesIO(res.content))["Zomato by day"]
        self.assertEqual(days.cell(row=4, column=3).value.date(), date(2026, 11, 1))  # one column per day of the period
        self.assertEqual(days.max_column, 2 + 30)
        alpha = [days.cell(row=5, column=c).value for c in range(3, 33)]
        self.assertEqual((alpha[0], alpha[9], alpha[1]), (4.0, 4.2, None))  # 1 Nov, 10 Nov, and a day with nothing collected

    def test_another_clients_brand_is_not_found(self):
        user = get_user_model().objects.create_user("other", password="x")
        from apps.outlets.models import ClientUser
        ClientUser.objects.create(user=user, client=Client.objects.create(name="Other"), role="admin")
        c = APIClient()
        c.force_authenticate(user)
        self.assertEqual(c.get(f"/api/brands/{self.brand.id}/ratings/xlsx").status_code, 404)
