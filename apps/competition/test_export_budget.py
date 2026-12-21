from unittest import mock

from django.test import TestCase

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client

from . import market_export as me
from .models import MarketRestaurant


class Mk:
    code, name = "zomato", "Zomato"
    class Error(Exception):
        pass


class ExportBudget(TestCase):
    def setUp(self):
        brand = Brand.objects.create(client=Client.objects.create(name="T"), name="Us", industry=Industry.objects.first())
        self.outlet = BrandOutlet.objects.create(brand=brand, outlet_name="Main", city="Delhi")
        self.have = MarketRestaurant.objects.create(platform="zomato", res_id="1", name="Stored", items=[{"name": "x"}], info={"address": "a"})

    def run_it(self, ids, budget):
        skipped, loaded = [], []
        fake = lambda mk, rid, place, force=False: loaded.append(rid) or MarketRestaurant.objects.create(platform="zomato", res_id=rid, name=f"N{rid}", items=[{"name": "y"}], info={"address": "a"})
        with mock.patch.object(me, "_area", return_value={"lat": 1}), mock.patch.object(me, "our_res_id", return_value=(None, "")), mock.patch.object(me, "load_menu", fake):
            rows = me._restaurants(Mk, self.outlet, ids, with_us=False, budget=budget, skipped=skipped)
        return [r.res_id for _, r, _ in rows], skipped, loaded

    def test_without_a_budget_everything_is_read(self):
        rows, skipped, loaded = self.run_it(["1", "2", "3"], None)
        self.assertEqual((rows, skipped, loaded), (["1", "2", "3"], [], ["2", "3"]))

    def test_a_spent_budget_uses_stored_menus_and_leaves_out_unread_ones(self):
        rows, skipped, loaded = self.run_it(["1", "2", "3"], -1)
        self.assertEqual((rows, loaded), (["1"], []))
        self.assertEqual([s[0] for s in skipped], ["2", "3"])
