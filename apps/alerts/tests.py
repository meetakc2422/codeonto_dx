

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import PushDevice

TOKEN = "ExponentPushToken[abc123]"


class PushDeviceTests(TestCase):
    def setUp(self):
        self.u1 = get_user_model().objects.create_user("a", password="x")
        self.u2 = get_user_model().objects.create_user("b", password="x")
        self.c = APIClient()
        self.c.force_authenticate(self.u1)

    def test_register_is_idempotent_and_moves_between_users(self):
        for _ in range(2):
            assert self.c.post("/api/push/device", {"token": TOKEN, "platform": "ios"}, format="json").status_code == 201
        assert PushDevice.objects.count() == 1
        c2 = APIClient(); c2.force_authenticate(self.u2)
        c2.post("/api/push/device", {"token": TOKEN}, format="json")  # a phone handed to someone else logs in
        assert PushDevice.objects.get().user == self.u2

    def test_rejects_bad_token_and_needs_login(self):
        assert self.c.post("/api/push/device", {"token": "nope"}, format="json").status_code == 400
        assert APIClient().post("/api/push/device", {"token": TOKEN}, format="json").status_code in (401, 403)

    def test_toggles_and_logout_delete_only_own_phone(self):
        self.c.post("/api/push/device", {"token": TOKEN}, format="json")
        r = self.c.patch("/api/push/settings", {"token": TOKEN, "offline_alerts": False, "online_alerts": True}, format="json")
        assert r.json() == {"offline_alerts": False, "online_alerts": True, "best_seller_alerts": True}
        c2 = APIClient(); c2.force_authenticate(self.u2)
        assert c2.get("/api/push/settings", {"token": TOKEN}).status_code == 404
        c2.delete("/api/push/device", {"token": TOKEN}, format="json")
        assert PushDevice.objects.count() == 1
        self.c.delete("/api/push/device", {"token": TOKEN}, format="json")
        assert PushDevice.objects.count() == 0
