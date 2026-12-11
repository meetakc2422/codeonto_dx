"""Item sales: a 419 (CSRF token no longer matches) asks Zomato for a fresh token and tries once more, as order history does."""

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import net  # noqa: E402
from zomato import item_sales, orders  # noqa: E402


class Answer:
    def __init__(self, status: int, body: dict | None = None, content: bytes = b""):
        self.status_code, self._body, self.content, self.headers = status, body or {}, content, {}
        self.ok = status < 400

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FreshToken(unittest.TestCase):
    def setUp(self):
        net.reset()
        self.addCleanup(net.reset)
        orders._TOKENS.clear()
        self.addCleanup(orders._TOKENS.clear)
        p = mock.patch.object(net, "_sleep", lambda s: None)
        p.start()
        self.addCleanup(p.stop)

    def test_a_419_gets_a_fresh_token_and_the_report_is_read(self):
        sent = []

        def post(url, **kw):
            sent.append((url, kw["headers"].get("x-zomato-csrft")))
            if url == orders.CSRF_URL:
                return Answer(200, {"csrf": "NEW"})
            return Answer(419) if len(sent) == 1 else Answer(200, {"presignedUrl": "https://s3/report"})

        with mock.patch("requests.post", post), mock.patch("requests.get", return_value=Answer(200, content=b"a,b\n")):
            text = item_sales._download({"csrf": "OLD"}, ["1"], date(2026, 12, 1), date(2026, 12, 1))
        self.assertEqual(text, "a,b\n")
        self.assertEqual([t for _, t in sent], ["OLD", "OLD", "NEW"])
        self.assertEqual(orders._TOKENS["OLD"], "NEW")  # the next request starts with the fresh token

    def test_still_419_with_no_fresh_token_is_a_login_problem(self):
        def post(url, **kw):
            return Answer(500) if url == orders.CSRF_URL else Answer(419)

        with mock.patch("requests.post", post):
            with self.assertRaises(PermissionError):
                item_sales._download({"csrf": "OLD"}, ["1"], date(2026, 12, 1), date(2026, 12, 1))


if __name__ == "__main__":
    unittest.main()
