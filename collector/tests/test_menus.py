"""Menu damage: what counts as lost, and when it is believed."""

import sys
import unittest
from unittest import mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import alerts, notify  # noqa: E402
from core.menus import back, compare, quiet, swiggy_items, zomato_items  # noqa: E402

AT = datetime(2026, 12, 17, 10, tzinfo=timezone.utc)


def dish(name="Dal", price=200, photo="https://b.zmtcdn.com/a.jpg", desc="Slow cooked", addon=True):
    return {"name": name, "price": price, "photo": photo, "desc": desc, "addon": addon}


def reads(*menus, every=timedelta(hours=2)):
    memory, out = menus[0], []
    for n, menu in enumerate(menus[1:], 1):
        memory, changes = compare(memory, menu, AT + n * every)
        out.append([(c["kind"], c["old"]) for c in changes])
    return memory, out


class Losses(unittest.TestCase):
    def test_a_loss_is_believed_the_second_time_and_only_once(self):
        bare = {"1": dish(photo="", desc="")}
        _, out = reads({"1": dish()}, bare, bare, bare)
        self.assertEqual(out, [[], [("photo", "https://b.zmtcdn.com/a.jpg"), ("desc", "Slow cooked")], []])

    def test_one_thin_reading_is_forgotten(self):
        _, out = reads({"1": dish()}, {"1": dish(photo="")}, {"1": dish()}, {"1": dish(photo="")})
        self.assertEqual(out, [[], [], []])

    def test_a_dish_has_to_be_missing_for_a_day(self):
        full, without = {"1": dish(), "2": dish("Naan")}, {"1": dish()}
        _, out = reads(full, *[without] * 13)
        self.assertEqual([i for i, c in enumerate(out) if c], [12])
        self.assertEqual(out[12][0][0], "gone")

    def test_new_ids_for_the_same_names_lose_nothing(self):
        memory, out = reads({"1": dish()}, {"9": dish()}, {"9": dish()})
        self.assertEqual((out, list(memory)), ([[], []], ["9"]))

    def test_prices_move_both_ways(self):
        _, out = reads({"1": dish()}, {"1": dish(price=250)}, {"1": dish(price=250)})
        self.assertEqual(out[1], [("price", "200")])

    def test_an_open_loss_closes_when_it_is_back(self):
        change = {"item_id": "1", "dish": "Dal", "kind": "photo", "old": "x"}
        self.assertFalse(back(change, {"1": dish(photo="")}))
        self.assertTrue(back(change, {"1": dish()}))
        self.assertTrue(back({**change, "kind": "price", "old": "200"}, {"1": dish()}))


class Quiet(unittest.TestCase):
    def test_a_quiet_dish_is_left_out_of_the_mail_for_its_outlet_only(self):
        found = [(1, "One", {"dish": "Dal"}), (2, "Two", {"dish": "Dal"})]
        self.assertEqual([n for n, _ in quiet(found, {(1, "Dal")})], ["Two"])


class Team(unittest.TestCase):
    def test_each_number_gets_the_lines_of_its_brands(self):
        lines = [(1, "Tandoor: Dal (photo removed)"), (2, "Danny: Wings (photo removed)")]
        numbers = [{"phone": "9000000001", "brands": None}, {"phone": "9000000002", "brands": {20}}, {"phone": "9000000003", "brands": {99}}]
        with mock.patch.object(notify, "_whatsapp", return_value=None) as send, mock.patch.object(alerts, "outlet_brands", return_value={1: 10, 2: 20}):
            with mock.patch.object(alerts, "team_numbers", return_value=[]):
                alerts.ops_whatsapp("Menu damage", "Zomato", lines)
            self.assertEqual(send.call_count, 0)
            with mock.patch.object(alerts, "team_numbers", return_value=numbers):
                alerts.ops_whatsapp("Menu damage", "Zomato", lines)
        self.assertEqual([(c.args[0], c.args[2][0]) for c in send.call_args_list], [("9000000001", "Menu damage (2)"), ("9000000002", "Menu damage (1)")])
        self.assertEqual(send.call_args.args[2][4], lines[1][1])


class Shapes(unittest.TestCase):
    def test_zomato(self):
        item = {"id": 5, "name": "Dal", "display_price": 200, "item_image_url": "u", "desc": "d", "modifier_group_ids": [1]}
        sec = lambda name: {"menu": {"name": name, "categories": [{"category": {"items": [{"item": item}]}}]}}
        self.assertEqual(zomato_items({"menu": {"menus": [sec("Recommended for you")]}}), {})
        self.assertEqual(zomato_items({"menu": {"menus": [sec("Mains")]}})["5"], {**dish(photo="u", desc="d"), "offer": None})

    def test_swiggy(self):
        info = {"id": "7", "name": "Dal", "price": 20000, "imageId": "abc", "description": "d [Energy: 9]", "addons": [{}]}
        card = {"card": {"card": {"title": "Mains", "itemCards": [{"card": {"info": info}}]}}}
        got = swiggy_items({"data": {"cards": [{"groupedCard": {"cardGroupMap": {"REGULAR": {"cards": [card]}}}}]}})["7"]
        self.assertEqual((got["price"], got["desc"], got["addon"], got["photo"].endswith("abc")), (200, "d", True, True))


if __name__ == "__main__":
    unittest.main()
