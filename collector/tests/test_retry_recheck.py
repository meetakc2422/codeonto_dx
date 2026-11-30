"""A refusal in the middle of a long run must not condemn the login on the first try."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import retry  # noqa: E402


class Recheck(unittest.TestCase):
    def test_no_refusal_is_one_call(self):
        calls = []
        got, used = retry.recheck(lambda c: calls.append(c) or "ok", "A", lambda: "A", sleep=lambda s: None)
        self.assertEqual((got, used, calls), ("ok", "A", ["A"]))

    def test_a_refusal_is_retried_with_the_login_saved_now_when_it_changed(self):
        seen = []

        def call(c):
            seen.append(c)
            if c == "old":
                raise PermissionError("refused")
            return "ok"
        got, used = retry.recheck(call, "old", lambda: "new", sleep=lambda s: self.fail("no waiting needed: the login changed"))
        self.assertEqual((got, used, seen), ("ok", "new", ["old", "new"]))

    def test_a_refusal_with_the_same_login_waits_and_tries_once_more(self):
        n, waited = [0], []

        def call(c):
            n[0] += 1
            if n[0] == 1:
                raise PermissionError("blip")
            return "ok"
        got, used = retry.recheck(call, "A", lambda: "A", wait=7, sleep=waited.append)
        self.assertEqual((got, used, waited), ("ok", "A", [7]))

    def test_still_refused_raises(self):
        def call(c):
            raise PermissionError("dead")
        with self.assertRaises(PermissionError):
            retry.recheck(call, "A", lambda: "A", wait=0, sleep=lambda s: None)


if __name__ == "__main__":
    unittest.main()
