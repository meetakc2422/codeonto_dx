"""One Google login that is switched off or refused must not stop the others; new ones are picked up without a restart."""

import contextlib
import unittest
from unittest import mock

import run
from core import db
from core.common import ConfigError
from google_business import reviews, session

ROWS = {"good": {"id": 1, "label": "good"}, "dead": {"id": 2, "label": "dead"}}
STORES = [{"outlet_id": 10, "location_id": "a", "business_account": "accounts/1", "account_id": 1, "brand": "A", "outlet_name": "one"},
          {"outlet_id": 11, "location_id": "b", "business_account": "accounts/2", "account_id": 2, "brand": "B", "outlet_name": "two"},
          {"outlet_id": 12, "location_id": "c", "business_account": "accounts/1", "account_id": 1, "brand": "C", "outlet_name": "three"}]


def get_account(cur, platform, label):
    if label not in ROWS:
        raise ConfigError(f"Platform account google/{label} is inactive")
    return ROWS[label]


@contextlib.contextmanager
def no_database():
    cur = mock.MagicMock()
    cur.fetchall.return_value = STORES
    yield cur


def credentials(data):
    if data["label"] == "dead":
        raise PermissionError("Google login expired or was revoked")
    return mock.Mock()


class GoogleLogins(unittest.TestCase):
    def test_the_working_login_still_fetches_and_a_refused_store_does_not_end_the_run(self):
        asked = []

        def get(_session, url, _params):
            asked.append(url)
            if "locations/a/" in url:
                raise PermissionError("403")
            return {}

        with mock.patch.object(db, "transaction", no_database), mock.patch.object(db, "get_account", get_account), \
                mock.patch.object(db, "load_credentials", lambda a: a), mock.patch.object(session, "credentials_from", credentials), \
                mock.patch.object(reviews, "config", lambda a: {}), mock.patch.object(reviews, "_get", get), \
                mock.patch("google.auth.transport.requests.AuthorizedSession", mock.Mock()):
            ok = reviews.run_all(["good", "dead", "agency"])
        self.assertFalse(ok)  # the dead login is still reported
        self.assertEqual([u.split("/locations/")[1].split("/")[0] for u in asked], ["a", "c"])

    def test_the_account_list_is_read_again_before_each_repeat(self):
        old = [("google", "good")]
        self.assertEqual(run._current(old, lambda: [("google", "new")]), [("google", "new")])
        self.assertEqual(run._current(old, None), old)

        def broken():
            raise OSError("database away")
        self.assertEqual(run._current(old, broken), old)


if __name__ == "__main__":
    unittest.main()
