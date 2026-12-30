"""District, Dineout and EazyDiner ids set on Brands & Outlets and by its CSV upload."""

from django.utils import timezone

from apps.metrics.models import EazyDinerOutlet

from .models import BrandOutlet, SwiggyOutlet, ZomatoOutlet
from .tests import Base

PAGE = "https://www.eazydiner.com/delhi-ncr/kafe-yaza-lodi-colony-721138"


class DineInTests(Base):
    def setUp(self):
        self.url = f"/api/brands/{self.brand_a.pk}/outlets"
        self.api = self.as_user(self.staff)

    def put(self, outlet=None, delete=(), **values):
        o = outlet or self.mine
        return self.api.put(self.url, {"outlets": [{"id": o.pk, "outlet_name": o.outlet_name, **values}], "delete_ids": list(delete)}, format="json")

    def shown(self, outlet=None):
        o = next(x for x in self.api.get(self.url).json()["outlets"] if x["id"] == (outlet or self.mine).pk)
        return o["zomato"], o["district"], o["dineout"], o["eazydiner"]

    def test_a_new_district_id_is_added_and_marked_as_dining(self):
        self.assertEqual(self.put(district="22979414", dineout="1488774", eazydiner=PAGE).status_code, 200)
        self.assertEqual(self.shown(), ("22979414", "22979414", "1488774", PAGE))
        z = ZomatoOutlet.objects.get(pk="22979414")
        self.assertEqual((z.is_dining, z.client, z.name), (True, self.acme, "Brand A"))
        self.put()  # a save without these keys changes none of them
        self.assertEqual(self.shown(), ("22979414", "22979414", "1488774", PAGE))
        self.put(district="", dineout="", eazydiner="")  # the id stays as the Zomato id
        self.assertEqual(self.shown(), ("22979414", "", "", ""))
        self.assertFalse(EazyDinerOutlet.objects.exists())

    def test_the_same_id_for_delivery_and_dining(self):
        ZomatoOutlet.objects.create(pk="500", name="Z", client=self.acme)
        self.assertEqual(self.put(zomato="500", district="500").status_code, 200)
        self.assertEqual(self.shown()[:2], ("500", "500"))

    def test_problems_are_explained_and_nothing_is_saved(self):
        ZomatoOutlet.objects.create(pk="500", name="Z", client=self.acme)
        ZomatoOutlet.objects.create(pk="600", name="Z", client=self.other)
        self.put(self.sibling, dineout="77", district="800", eazydiner=PAGE)
        for values, words in (({"zomato": "500", "district": "501"}, "add a separate outlet"), ({"district": "600"}, "another client"),
                              ({"district": "800"}, "already used by Brand A · Sibling"), ({"dineout": "77"}, "already used"), ({"dineout": "7x"}, "must be a number"),
                              ({"dineout": "5", "eazydiner": "721138"}, "page link"), ({"eazydiner": PAGE}, "already used"), ({"eazydiner": "https://evil.com/a/b-123"}, "page link")):
            r = self.put(**values)
            self.assertEqual(r.status_code, 400, values)
            self.assertIn(words, r.json()["detail"])
        self.assertEqual(self.shown(), (None, "", "", ""))

    def test_a_changed_page_drops_the_old_offers(self):
        self.put(eazydiner=PAGE)
        EazyDinerOutlet.objects.update(offers=[{"kind": "booking", "title": "x", "left": None}], read_at=timezone.now(), tried_at=timezone.now())
        self.put(eazydiner=PAGE)
        self.assertEqual(len(EazyDinerOutlet.objects.get().offers), 1)
        self.put(eazydiner="delhi-ncr/another-place-1234")
        e = EazyDinerOutlet.objects.get()
        self.assertEqual((e.code, e.offers, e.tried_at), ("delhi-ncr/another-place-1234", [], None))

    def test_ids_of_a_row_merged_away_move_over(self):
        self.put(self.sibling, dineout="77", district="800", eazydiner=PAGE)
        r = self.put(delete=[self.sibling.pk], dineout="77", district="800", eazydiner=PAGE)
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(self.shown(), ("800", "800", "77", PAGE))
        self.assertFalse(BrandOutlet.objects.filter(pk=self.sibling.pk).exists())

    def test_only_staff_see_or_change_them(self):
        self.assertNotIn("dineout", self.as_user(self.owner).get(self.url).json()["outlets"][0])
        self.assertEqual(self.as_user(self.owner).put(self.url, {"outlets": []}, format="json").status_code, 403)

    def upload(self, text, commit=True):
        return self.api.post(self.url + "/import", {"csv": text, "commit": commit}, format="json").json()

    def test_sheet_upload(self):
        SwiggyOutlet.objects.create(pk="9", name="S", client=self.acme)
        head = "store_name,swiggy_id,District Res ID,Dineout Res ID,eazydiner_link\n"
        res = self.upload(head + f"Mine,9,800,77,{PAGE}\nNew one,,801,N/A,CLOSED\n")
        self.assertTrue(res["committed"], res)
        self.assertEqual(self.shown(), ("800", "800", "77", PAGE))
        new = BrandOutlet.objects.get(outlet_name="New one")
        self.assertEqual(self.shown(new), ("801", "801", "", ""))
        self.upload("store_name,district_id,dineout_id\nMine,,\n")
        self.assertEqual(self.shown(), ("800", "800", "77", PAGE))
        bad = self.upload(head + "Mine,9,800,77,721138\nSibling,,802,77,\n")
        self.assertFalse(bad["committed"])
        self.assertIn("page link", bad["rows"][0]["errors"][0])
        self.assertIn("repeats line 2", bad["rows"][1]["errors"][0])
        self.assertIn("need store_name", self.upload("zomato_res_id,swiggy_id,dineout_id\n1,2,3\n")["file_errors"][0])
