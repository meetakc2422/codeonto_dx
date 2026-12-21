from django.core.management import call_command
from django.test import TestCase

from apps.masters.models import Industry
from apps.outlets.management.commands.map_from_sheet import plan, sheet_rows
from apps.outlets.models import Brand, BrandOutlet, Client, SwiggyOutlet, ZomatoOutlet


class MapFromSheet(TestCase):
    def setUp(self):
        self.c = Client.objects.create(name="C")
        self.other = Client.objects.create(name="O")
        self.b = Brand.objects.create(client=self.c, name="Chelvies Coffee", industry=Industry.objects.first())
        self.z1 = ZomatoOutlet.objects.create(res_id="1", name="x", client=self.c)
        self.s1 = SwiggyOutlet.objects.create(swiggy_id="11", name="x", client=self.c)
        self.z2 = ZomatoOutlet.objects.create(res_id="2", name="y", client=self.c, city="Delhi")
        self.z3 = ZomatoOutlet.objects.create(res_id="3", name="z", client=self.other)
        self.z4 = ZomatoOutlet.objects.create(res_id="4", name="free")
        self.o = BrandOutlet.objects.create(brand=self.b, outlet_name="A", zomato=self.z1)
        self.path = "/tmp/_sheet_test.csv"
        open(self.path, "w").write("Brand Name,Outlets,Delivery,\n,,Z Res ID,S Res ID\nChelvies Coffee,A,1,11\nChelvies Coffee,B,2,\n"
                                   "Chelvies Coffee,C,3,\nChelvies Coffee,F,4,\nChelvies Coffee,D,CLOSED,CLOSED\nNobody,E,9,\nTotal,,5,5\n")

    def test_plan(self):
        got = {d["row"]["outlet"]: d["status"] for d in plan(sheet_rows(self.path))}
        self.assertEqual(got, {"A": "fill", "B": "create", "C": "blocked", "F": "create", "D": "no ids", "E": "brand not found"})

    def test_report_changes_nothing_and_apply_fills(self):
        call_command("map_from_sheet", self.path)
        self.assertIsNone(BrandOutlet.objects.get(pk=self.o.pk).swiggy_id)
        call_command("map_from_sheet", self.path, "--apply")
        self.assertEqual(BrandOutlet.objects.get(pk=self.o.pk).swiggy_id, "11")
        self.assertEqual(BrandOutlet.objects.count(), 1)
        call_command("map_from_sheet", self.path, "--apply", "--create")
        self.assertEqual(BrandOutlet.objects.count(), 3)
        self.z4.refresh_from_db()
        self.assertEqual(self.z4.client_id, self.c.pk)


class CreateClients(TestCase):
    def test_groups_and_reuse(self):
        import io
        from django.core.management import call_command
        path = "/tmp/_groups_test.txt"
        open(path, "w").write("Neelkanth: Neelkanth Sweets; Melt Bakery\nSolo\n")
        call_command("create_clients", groups=path, stdout=io.StringIO())
        self.assertEqual(Client.objects.count(), 0)
        call_command("create_clients", groups=path, apply=True, stdout=io.StringIO())
        call_command("create_clients", groups=path, apply=True, stdout=io.StringIO())
        self.assertEqual(Client.objects.count(), 2)
        self.assertEqual(sorted(Brand.objects.values_list("name", flat=True)), ["Melt Bakery", "Neelkanth Sweets", "Solo"])


class PunctuationMatch(TestCase):
    def test_brand_matched_ignoring_punctuation(self):
        c = Client.objects.create(name="cake o clocks")
        Brand.objects.create(client=c, name="cake o clocks", industry=Industry.objects.first())
        path = "/tmp/_punct_test.csv"
        open(path, "w").write("Brand Name,Outlets,Delivery,\n,,Z,S\nCake 'O' Clocks,A,5,\n")
        self.assertEqual(plan(sheet_rows(path))[0]["status"], "blocked")  # brand found (the id is just not in the catalog)
        import io
        call_command("create_clients", from_sheet=path, apply=True, stdout=io.StringIO())
        self.assertEqual(Client.objects.count(), 1)


class Alias(TestCase):
    def test_alias_points_a_sheet_name_at_an_app_brand(self):
        c = Client.objects.create(name="Kendo Ramen Bar")
        Brand.objects.create(client=c, name="Kendo", industry=Industry.objects.first())
        path = "/tmp/_alias_test.csv"
        open(path, "w").write("Brand Name,Outlets,Delivery,\n,,Z,S\nKendo Ramen Bar,Okhla,5,\n")
        self.assertEqual(plan(sheet_rows(path))[0]["status"], "brand not found")
        self.assertEqual(plan(sheet_rows(path), {"kendoramenbar": "Kendo"})[0]["status"], "blocked")
