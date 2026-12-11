import unittest
from unittest import mock

from google_business import session


class DashboardConnectedLogins(unittest.TestCase):
    def run_with_ref(self, ref):
        cur = mock.MagicMock()
        txn = mock.MagicMock()
        txn.__enter__.return_value = cur
        with mock.patch.object(session.db if hasattr(session, "db") else __import__("core.db", fromlist=["db"]), "transaction", return_value=txn), \
             mock.patch("core.db.get_account", return_value={"credentials_ref": ref}), \
             mock.patch.object(session, "config", side_effect=AssertionError("must not look for a browser login")):
            return session.run("c1-client", headless=False)

    def test_a_login_kept_in_the_database_has_nothing_to_renew(self):
        self.assertTrue(self.run_with_ref("db:google:7"))

    def test_a_file_login_still_goes_through_the_normal_path(self):
        with self.assertRaises(AssertionError):
            self.run_with_ref("file:sessions/google_agency.json")


if __name__ == "__main__":
    unittest.main()
