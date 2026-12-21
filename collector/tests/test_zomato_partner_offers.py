import unittest
from datetime import date

from zomato import partner_offers as z


def screen(*texts):
    return {"results": [{"snippet": {"title": {"text": t}}} for t in texts]}


def card(kind, title, status="ACTIVE", dates=None):
    return [kind, title, status, "Cafe Delhi Heights, Airoli, Mumbai", *([dates] if dates else []), "Gross sales from offers", "₹0",
            "Orders from offers", "0", "Effective discount", "0.0%", "Discounts spends", "₹0", "Manage offer"]


class ZomatoPartnerOffers(unittest.TestCase):
    def test_the_screen_seen_for_cafe_delhi_heights(self):
        resp = screen("Cafe Delhi Heights", "Overall performance", "Campaign performance", "Active", "There are no active offers", "7",
                      *card("Flat Discount", "Flat ₹3000 off above ₹19999", dates="From 02 Dec 2026 to 01 Jan 2031"),
                      *card("Flat Discount", "Flat ₹5000 off above ₹39999", dates="From 02 Dec 2026 to 01 Jan 2031"),
                      *card("Base Offer", "Flat 20% off"), *card("Deal of the Hour", "Flat 50% off"),
                      "Approval pending", "There are no offers pending approval", "0", "Scheduled", "0", "Stopped", "0")
        rows = z.parse(resp)
        self.assertEqual([r["title"] for r in rows], ["Flat ₹3000 off above ₹19999", "Flat ₹5000 off above ₹39999", "Flat 20% off", "Flat 50% off"])
        flat, base, deal = rows[0], rows[2], rows[3]
        self.assertEqual((flat["tag"], flat["discount_pct"], flat["discount_cap"], flat["min_order"]), ("Flat Discount", 300000, 0, 19999))
        self.assertEqual((flat["start_date"], flat["end_date"]), (date(2026, 12, 2), date(2031, 1, 1)))
        self.assertEqual((base["tag"], base["discount_pct"], base["min_order"], base["start_date"]), ("Base Offer", 20, 0, None))
        self.assertEqual((deal["tag"], deal["discount_pct"]), ("Deal of the Hour", 50))
        self.assertEqual(len({r["subscription_id"] for r in rows}), 4)  # each card has its own key

    def test_percentage_with_a_cap_and_a_minimum(self):
        self.assertEqual(z.discount("20% OFF up to ₹100 above ₹299"), {"pct": 20, "cap": 100, "min_order": 299})
        self.assertEqual(z.discount("Flat ₹150 off"), {"pct": 15000, "cap": 0, "min_order": 0})

    def test_wording_not_understood_is_kept_without_a_size(self):
        rows = z.parse(screen(*card("Freebie", "Free dessert on orders above ₹500")))
        self.assertEqual((rows[0]["title"], rows[0]["discount_pct"]), ("Free dessert on orders above ₹500", None))

    def test_no_cards_means_no_rows(self):
        self.assertEqual(z.parse(screen("Overall performance", "There are no active offers")), [])


if __name__ == "__main__":
    unittest.main()
