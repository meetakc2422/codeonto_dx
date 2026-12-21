import contextlib
import unittest
from unittest import mock

from core import db, review_tags

ROWS = [{"id": i, "body": f"review {i}", "rating": 1} for i in range(1, 9)]


@contextlib.contextmanager
def fake_database(saved):
    cur = mock.MagicMock()
    cur.fetchall.return_value = ROWS
    cur.execute.side_effect = lambda sql, params=None: saved.append(params) if sql.startswith("UPDATE") else None
    yield cur


class ReviewTags(unittest.TestCase):
    def run_job(self, answers):
        saved = []
        with mock.patch.object(db, "transaction", lambda: fake_database(saved)), mock.patch.object(review_tags, "ask", answers):
            return review_tags.run_all(["-"]), saved

    def test_tags_are_saved_with_the_text_they_were_made_from_and_one_bad_answer_is_skipped(self):
        def ask(body, rating):
            if body == "review 2":
                raise ValueError("not JSON")
            return {"cold": "negative"}
        ok, saved = self.run_job(ask)
        self.assertTrue(ok)
        self.assertEqual([p[1] for p in saved], [1, 3, 4, 5, 6, 7, 8])
        self.assertIn('"t": {"cold": "negative"}', saved[0][0])

    def test_stops_when_ollama_is_not_answering(self):
        asked = []

        def ask(body, rating):
            asked.append(body)
            raise ConnectionError("refused")
        ok, saved = self.run_job(ask)
        self.assertFalse(ok)
        self.assertEqual((len(asked), saved), (review_tags.MAX_FAILURES, []))


if __name__ == "__main__":
    unittest.main()
