from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from .models import MenuChange, MenuWatch, OutletMenu

URL = "/api/staff/menu-changes"


class MenuChangesApi(TestCase):
    def setUp(self):
        client = Client.objects.create(name="Acme")
        self.outlet = BrandOutlet.objects.create(brand=Brand.objects.create(client=client, name="Tandoor", industry=Industry.objects.first()), outlet_name="Sector 29")
        self.change = MenuChange.objects.create(outlet=self.outlet, platform="zomato", item_id="1", dish="Dal Makhani", kind="photo",
                                                old="https://x/a.jpg", photo=b"jpegbytes", photo_type="image/jpeg", seen_at=timezone.now())
        MenuWatch.objects.create(outlet=self.outlet)
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("s", password="x", is_staff=True))

    def test_open_changes_their_photo_and_closing_one(self):
        d = self.api.get(URL, {"outlet": self.outlet.id}).data
        self.assertEqual((d["open"][0]["dish"], d["open"][0]["has_photo"]), ("Dal Makhani", True))
        photo = self.api.get(f"{URL}/{self.change.id}/photo")
        self.assertEqual((photo.content, photo["Content-Disposition"]), (b"jpegbytes", 'attachment; filename="Dal-Makhani.jpeg"'))
        self.assertEqual(self.api.post(f"{URL}/{self.change.id}").status_code, 200)
        d = self.api.get(URL, {"outlet": self.outlet.id}).data
        self.assertEqual((d["open"], d["closed"][0]["closed_how"]), ([], "ok"))

    def test_each_outlet_carries_what_is_wrong_with_it(self):
        dish = lambda name, **kw: {"name": name, "photo": "u", "desc": "d", **kw}
        OutletMenu.objects.create(outlet=self.outlet, platform="zomato", checked_at=timezone.now(), items={
            "1": dish("Fine"), "2": dish("Bare", photo="", desc=""), "3": dish("Just lost", pending={"desc": ["2026-12-17T10:00:00+00:00", 1]})})
        row = self.api.get(URL).data["outlets"][0]
        self.assertEqual((row["id"], row["no_photo"], row["no_desc"], row["changes"]), (self.outlet.id, 1, 2, 1))
        self.assertEqual(row["apps"]["zomato"], {"no_photo": 1, "no_desc": 2, "changes": 1})
        app = self.api.get(URL, {"outlet": self.outlet.id}).data["apps"][0]
        self.assertEqual([d["name"] for d in app["dishes"]], ["Bare", "Just lost"])

    def test_only_picked_outlets_are_watched(self):
        watch = "/api/staff/menu-watch"
        OutletMenu.objects.create(outlet=self.outlet, platform="zomato", checked_at=timezone.now(), items={})
        self.assertEqual(self.api.post(watch, {"outlet_ids": []}, format="json").data["outlets"][0]["watched"], False)
        self.assertEqual((self.api.get(URL).data["outlets"], OutletMenu.objects.count()), ([], 0))
        self.assertTrue(self.api.post(watch, {"outlet_ids": [self.outlet.id]}, format="json").data["outlets"][0]["watched"])
        self.assertEqual(len(self.api.get(URL).data["outlets"]), 1)

    def test_a_note_stays_with_its_dish_until_cleared(self):
        OutletMenu.objects.create(outlet=self.outlet, platform="zomato", checked_at=timezone.now(), items={"1": {"name": "Bare", "photo": "", "desc": "d"}})
        note = lambda text: self.api.post("/api/staff/menu-notes", {"outlet_id": self.outlet.id, "platform": "zomato", "dish": "Bare", "note": text}, format="json")
        dish = lambda: self.api.get(URL, {"outlet": self.outlet.id}).data["apps"][0]["dishes"][0]
        self.assertEqual(note("Shoot on Friday").status_code, 200)
        self.assertEqual((dish()["note"], dish()["note_by"]), ("Shoot on Friday", "s"))
        note("")
        self.assertEqual(dish()["note"], "")
        body = {"outlet_id": self.outlet.id, "platform": "zomato", "dish": "Bare", "note": "", "quiet_until": "2026-12-25"}
        self.assertEqual(self.api.post("/api/staff/menu-notes", body, format="json").status_code, 200)
        self.assertEqual(str(dish()["quiet_until"]), "2026-12-25")
        self.assertEqual(self.api.post("/api/staff/menu-notes", {**body, "quiet_until": "soon"}, format="json").status_code, 400)

    def test_the_team_numbers_are_replaced_as_a_list(self):
        url = "/api/staff/team-numbers"
        post = lambda *phones: self.api.post(url, {"numbers": [{"phone": p, "name": "Ops"} for p in phones]}, format="json")
        self.assertEqual([n["phone"] for n in post("90000 00001", "+91 9000000002").data["numbers"]], ["919000000001", "919000000002"])
        self.assertEqual(post("123").status_code, 400)
        self.assertEqual(len(self.api.get(url).data["numbers"]), 2)
        self.assertEqual(post().data["numbers"], [])
        one = lambda **kw: self.api.post(url, {"numbers": [{"phone": "9000000001", **kw}]}, format="json")
        self.assertEqual(one(all_brands=False, brand_ids=[]).status_code, 400)
        got = one(all_brands=False, brand_ids=[self.outlet.brand_id]).data
        self.assertEqual((got["numbers"][0]["all_brands"], got["numbers"][0]["brand_ids"]), (False, [self.outlet.brand_id]))
        self.assertEqual([b["id"] for b in got["brands"]], [self.outlet.brand_id])

    def test_a_number_can_follow_a_team_with_brands_added(self):
        url = "/api/staff/team-numbers"
        client = self.outlet.brand.client
        client.team = "gurgaon"
        client.save()
        one = lambda **kw: self.api.post(url, {"numbers": [{"phone": "9000000001", "all_brands": False, **kw}]}, format="json")
        got = one(team="gurgaon", brand_ids=[]).data
        self.assertEqual((got["numbers"][0]["team"], got["numbers"][0]["brand_ids"]), ("gurgaon", []))
        self.assertEqual({t["code"]: t["brands"] for t in got["teams"]}, {"gurgaon": 1, "malviya_nagar": 0})
        self.assertEqual(one(team="gurgaon", brand_ids=[self.outlet.brand_id]).data["numbers"][0]["brand_ids"], [self.outlet.brand_id])
        self.assertEqual(one(team="nowhere").status_code, 400)
        self.assertEqual(one(team="gurgaon", all_brands=True).data["numbers"][0]["team"], "")

    def test_only_staff_see_anything(self):
        self.api.force_authenticate(get_user_model().objects.create_user("o", password="x"))
        self.assertEqual(self.api.get(URL).status_code, 403)
