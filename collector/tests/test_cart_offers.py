import unittest

from swiggy import cart_offers as c


def field(num: int, text: str) -> bytes:
    data = text.encode()
    return bytes([(num << 3) | 2, len(data)]) + data


class CartOffers(unittest.TestCase):
    def test_reads_text_out_of_nested_protobuf(self):
        inner = field(1, "Add ₹349 more to get 'Flat ₹125 Off'") + field(2, "<b>with 'FLAT125'</b>")
        msg = bytes([0x08, 0x96, 0x01]) + field(3, "done successfully") + bytes([(4 << 3) | 2, len(inner)]) + inner
        texts = c.strings(msg)
        self.assertIn("Add ₹349 more to get 'Flat ₹125 Off'", texts)
        self.assertIn("<b>with 'FLAT125'</b>", texts)

    def test_the_reply_seen_for_cake_palace(self):
        texts = ["'Item at ₹599' added in your cart", "Saved ₹601 on your order!", "'Free Molten Choco Lava' worth ₹99 unlocked",
                 "Already added in your cart!", "Add ₹349 more to get 'Flat ₹125 Off'", "<b>with 'FLAT125'</b>"]
        got = c.read_nudge(texts)
        self.assertEqual(got["next"], {"title": "Flat ₹125 Off", "code": "FLAT125", "more": 349.0})
        self.assertEqual(got["unlocked"], ["Free Molten Choco Lava"])

    def test_a_coupon_the_cart_already_qualifies_for(self):
        got = c.read_nudge(["done successfully", "'FLAT150' unlocked!", "Apply coupon to save ₹150!", "Add ₹54 more to get 'Flat ₹200 Off'", "<b>with 'NEWJOY'</b>"])
        self.assertEqual((got["applied"], got["next"]["code"], got["next"]["more"]), (["FLAT150"], "NEWJOY", 54.0))

    def test_nothing_left_to_unlock(self):
        self.assertEqual(c.read_nudge(["Saved ₹200 on your order!"]), {"next": None, "unlocked": [], "applied": []})

    def test_cheapest_priced_item_in_stock(self):
        menu = {"cards": [{"info": {"id": 1, "name": "Choco Lava", "price": 9900}},  # under ₹100: often the freebie itself
                          {"info": {"id": 2, "name": "Cake", "price": 59900}}, {"info": {"id": 3, "name": "Brownie", "defaultPrice": 14900}},
                          {"info": {"id": 4, "name": "Sold out", "price": 12900, "inStock": 0}}]}
        self.assertEqual(c.cheapest_item(menu), {"id": "3", "price": 149.0, "name": "Brownie"})

    def test_body_describes_the_cart(self):
        b = c.body("20496", {"id": "3", "price": 149.0}, 3, "134")
        self.assertEqual(b["cartTotal"]["value"], 447.0)
        items = b["menuItemCartUpdateRequest"]["menu_progress_bar"]["items_ctx"]["items"]
        self.assertEqual((items[0]["count"], items[0]["item_id"], b["restaurant_id"]), (3, "3", "20496"))


if __name__ == "__main__":
    unittest.main()
