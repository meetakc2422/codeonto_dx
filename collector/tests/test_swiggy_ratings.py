"""One refused outlet id must not stop the ratings of the others."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from swiggy import ratings  # noqa: E402


def row(i):
    return {"res_id": i, "rating": 4.0, "count": 10, "week_rating": None, "week_count": 0}


def fake_query(bad):
    def q(token, ids):
        if any(i in bad for i in ids):
            raise ratings.RefusedOutlets("Invalid Outlet ID/Unauthorised")
        return [row(i) for i in ids]
    return q


class Isolate(unittest.TestCase):
    def test_good_ids_are_kept_and_the_refused_one_is_named(self):
        ids = [str(n) for n in range(1, 41)]
        refused = []
        with mock.patch.object(ratings, "_query", fake_query({"17"})):
            got = ratings.fetch("t", ids, refused)
        self.assertEqual(refused, ["17"])
        self.assertEqual(len(got), 39)
        self.assertNotIn("17", {r["res_id"] for r in got})

    def test_two_refused_ids(self):
        ids = [str(n) for n in range(1, 31)]
        refused = []
        with mock.patch.object(ratings, "_query", fake_query({"3", "29"})):
            got = ratings.fetch("t", ids, refused)
        self.assertEqual(sorted(refused), ["29", "3"])
        self.assertEqual(len(got), 28)

    def test_a_login_that_refuses_everything_gives_up(self):
        ids = [str(n) for n in range(1, 101)]
        with mock.patch.object(ratings, "_query", fake_query(set(ids))):
            with self.assertRaises(ratings.RefusedOutlets):
                ratings.fetch("t", ids, [])

    def test_a_clean_batch_makes_one_request(self):
        calls = []
        with mock.patch.object(ratings, "_query", lambda t, ids: calls.append(1) or [row(i) for i in ids]):
            ratings.fetch("t", ["1", "2", "3"], [])
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
