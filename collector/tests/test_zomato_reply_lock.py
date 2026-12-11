import os
import unittest
from unittest.mock import patch

from zomato import replies

URL = os.getenv("SOCIALSPORK_DATABASE_URL")


@unittest.skipUnless(URL, "needs SOCIALSPORK_DATABASE_URL")
class ReplyLockTests(unittest.TestCase):
    def test_second_run_waits_for_the_first(self):
        import psycopg
        with patch.object(replies, "_run", return_value=True) as work:
            with psycopg.connect(URL, autocommit=True) as other:  # another replies run holding the lock
                other.execute("SELECT pg_advisory_lock(%s)", (replies.LOCK_KEY,))
                self.assertTrue(replies.run_all(["main"]))
                work.assert_not_called()
                other.execute("SELECT pg_advisory_unlock(%s)", (replies.LOCK_KEY,))
            self.assertTrue(replies.run_all(["main"]))
            work.assert_called_once()
            self.assertTrue(replies.run_all(["main"]))  # the lock was given back
            self.assertEqual(work.call_count, 2)

    def test_lock_is_given_back_after_a_crash(self):
        with patch.object(replies, "_run", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                replies.run_all(["main"])
        with patch.object(replies, "_run", return_value=True) as work:
            replies.run_all(["main"])
            work.assert_called_once()


if __name__ == "__main__":
    unittest.main()
