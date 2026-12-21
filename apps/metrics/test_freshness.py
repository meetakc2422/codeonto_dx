from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser


class FreshnessRespectsPagesTests(TestCase):
    """A late-data notice names only data from pages the client can open: no "Payouts not updated" for a client with no payouts page."""

    @classmethod
    def setUpTestData(cls):
        cls.client_row = Client.objects.create(name="Drums", hidden_pages=["reconciliation", "stock_outs"])
        cls.brand = Brand.objects.create(client=cls.client_row, name="Drums Brand", industry=Industry.objects.first())
        BrandOutlet.objects.create(brand=cls.brand, outlet_name="Alpha")
        cls.owner = get_user_model().objects.create_user("owner", password="x")
        ClientUser.objects.create(user=cls.owner, client=cls.client_row, role="admin")
        cls.staff = get_user_model().objects.create_user("ops", password="x", is_staff=True)

    def keys(self, user):
        cache.clear()
        c = APIClient()
        c.force_authenticate(user)
        return {s["key"] for s in c.get(f"/api/brands/{self.brand.id}/freshness").json()["sources"]}

    def test_a_client_does_not_see_sources_of_pages_switched_off_for_them(self):
        keys = self.keys(self.owner)
        self.assertNotIn("payouts", keys)
        self.assertNotIn("stock_outs", keys)
        self.assertIn("sales", keys)
        self.assertIn("reviews", keys)

    def test_staff_see_every_source(self):
        self.assertTrue({"payouts", "stock_outs", "sales", "reviews", "orders", "item_sales", "uptime"} <= self.keys(self.staff))
