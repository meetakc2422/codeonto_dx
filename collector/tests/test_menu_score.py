import unittest

from zomato.menu_score import parse

REPLY = {"success": True, "data": {"heroSection": {"subtitle": "Top restaurants in your area have a menu score of 90%", "menuScore": 87,
                                                    "lastUpdatedAt": "Last updated on 6:13 pm, 12/11/2026"},
                                   "featuresSection": [{"featuresList": [{"title": "Simplify your menu structure", "slug": "browsability"},
                                                                         {"title": "Add relevant add-ons", "slug": "addon"}]}]}}


class ParseTests(unittest.TestCase):
    def test_reads_the_score_the_area_figure_and_the_suggestions(self):
        got = parse(REPLY)
        self.assertEqual((got["score"], got["area_top"]), (87, 90))
        self.assertEqual([o["slug"] for o in got["opportunities"]], ["browsability", "addon"])

    def test_no_score_is_none(self):
        self.assertIsNone(parse({"success": False}))
        self.assertIsNone(parse({"success": True, "data": {}}))


if __name__ == "__main__":
    unittest.main()
