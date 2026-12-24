"""District dine-in reviews: reading a page, and when to stop. The pages are built here in the app's shape, with made-up people."""

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato import dining_reviews as d  # noqa: E402

NOW = datetime.now(d.IST)
F = d._field


def nest(value: bytes, *path: int) -> bytes:
    for n in reversed(path):
        value = F(n, value)
    return value


def review(rid, age="2 days ago", stars="2.0", body="Cold food", reply=""):
    head = F(1, nest(b"Asha", 1)) + F(2, nest(f"{age} | Verified visit".encode(), 1)) + F(7, nest(stars.encode(), 1, 1))
    link = F(5, F(2, f"edition://generic_listings?page_type=review_post&res_id=1&review_id={rid}".encode()))
    out = F(2, F(42, F(1, F(2, head)))) + F(2, F(3, F(1, F(1, nest(body.encode(), 1)) + link)))
    if reply:
        out += F(2, F(49, F(1, F(2, F(3, nest(b"1 day ago", 1)) + F(5, nest(reply.encode(), 1, 1))))))
    return out


def page(*reviews, following="20"):
    return b"".join(reviews) + F(4, following.encode()) + bytes([5 << 3, 1 if following else 0])


class PageTests(unittest.TestCase):
    def test_a_review_and_its_reply(self):
        rows, following = d.parse_page(page(review(11, reply="Sorry Asha"), review(10, stars="5.0")), NOW)
        self.assertEqual(following, "20")
        a, b = rows
        self.assertEqual((a["ext"], a["author"], a["rating"], a["body"], a["reply"], a["verified"]), ("11", "Asha", 2.0, "Cold food", "Sorry Asha", True))
        self.assertEqual((b["ext"], b["rating"], b["reply"]), ("10", 5.0, ""))
        self.assertAlmostEqual((NOW - a["at"]).total_seconds(), 2 * 86400, delta=5)

    def test_long_text_loses_the_read_more_marker(self):
        rows, _ = d.parse_page(page(review(1, body="Very slow...<semibold-300|{color.text.primary|Read more}>")), NOW)
        self.assertEqual(rows[0]["body"], "Very slow…")

    def test_years_are_understood(self):
        self.assertEqual((NOW - d.age_to_date("2 years ago", NOW)).days, 730)

    def test_the_last_page_has_no_next(self):
        self.assertEqual(d.parse_page(page(review(1), following=""), NOW)[1], "")


class CollectTests(unittest.TestCase):
    def go(self, pages, known=(), days=30, all_since=False):
        asked = []

        def get(offset):
            asked.append(offset)
            return pages[offset]
        rows = d.collect(get, lambda ids: set(ids) & set(known), NOW - timedelta(days=days), all_since)
        return [r["ext"] for r in rows if not r["known"]], asked

    def test_stops_at_the_first_page_with_a_known_review(self):
        pages = {"": page(review(9), review(8)), "20": page(review(7), review(6), following="40"), "40": page(review(5))}
        self.assertEqual(self.go(pages, known=["6"]), (["9", "8", "7"], ["", "20"]))

    def test_first_run_stops_at_the_start_date(self):
        pages = {"": page(review(9)), "20": page(review(8), review(7, age="2 months ago"), following="40")}
        self.assertEqual(self.go(pages), (["9", "8"], ["", "20"]))

    def test_a_backfill_goes_past_known_reviews(self):
        pages = {"": page(review(9)), "20": page(review(8), following="")}
        self.assertEqual(self.go(pages, known=["9"], all_since=True), (["8"], ["", "20"]))

    def test_a_page_that_repeats_ends_it(self):
        same = page(review(9))
        self.assertEqual(self.go({"": same, "20": same}), (["9"], ["", "20"]))

    def test_an_outlet_without_reviews(self):
        self.assertEqual(self.go({"": page(following="")}), ([], [""]))


if __name__ == "__main__":
    unittest.main()
