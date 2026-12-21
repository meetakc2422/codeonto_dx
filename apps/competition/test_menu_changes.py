from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from .models import MenuChange

URL = "/api/staff/menu-changes"


class MenuChangesApi(TestCase):
    def setUp(self):
        client = Client.objects.create(name="Acme")
        self.outlet = BrandOutlet.objects.create(brand=Brand.objects.create(client=client, name="Kendo", industry=Industry.objects.first()), outlet_name="Sector 29")
        self.change = MenuChange.objects.create(outlet=self.outlet, platform="zomato", item_id="1", dish="Dal Makhani", kind="photo",
                                                old="https://x/a.jpg", photo=b"jpegbytes", photo_type="image/jpeg", seen_at=timezone.now())
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))

    def test_open_changes_their_photo_and_closing_one(self):
        d = self.api.get(URL, {"brand": self.outlet.brand_id}).data
        self.assertEqual((d["open_total"], d["open"][0]["dish"], d["open"][0]["has_photo"]), (1, "Dal Makhani", True))
        photo = self.api.get(f"{URL}/{self.change.id}/photo")
        self.assertEqual((photo.content, photo["Content-Disposition"]), (b"jpegbytes", 'attachment; filename="Dal-Makhani.jpeg"'))
        self.assertEqual(self.api.post(f"{URL}/{self.change.id}").status_code, 200)
        d = self.api.get(URL).data
        self.assertEqual((d["open_total"], d["closed"][0]["closed_how"]), (0, "ok"))

    def test_another_brand_sees_nothing_and_only_staff_see_anything(self):
        self.assertEqual(self.api.get(URL, {"brand": self.outlet.brand_id + 1}).data["open_total"], 0)
        self.api.force_authenticate(get_user_model().objects.create_user("o", password="x"))
        self.assertEqual(self.api.get(URL).status_code, 403)
