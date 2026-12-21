import unittest
from unittest import mock

import requests

from google_business import replies


def answer(status, body=None):
    r = mock.MagicMock()
    r.status_code = status
    r.json.return_value = body if body is not None else {}
    r.text = str(body or "")
    return r


ROW = {"name": "accounts/1/locations/2/reviews/abc", "business_account": "accounts/1", "location_id": "2", "external_review_id": "abc"}


class PostReply(unittest.TestCase):
    def post(self, status=None, body=None, exc=None):
        session = mock.MagicMock()
        if exc:
            session.put.side_effect = exc
        else:
            session.put.return_value = answer(status, body)
        return replies.post_reply(session, ROW, "Thanks!"), session

    def test_a_posted_reply_goes_to_the_review_name_with_the_comment(self):
        (outcome, _), session = self.post(200)
        self.assertEqual(outcome, "ok")
        url = session.put.call_args.args[0]
        self.assertTrue(url.endswith("accounts/1/locations/2/reviews/abc/reply"))
        self.assertEqual(session.put.call_args.kwargs["json"], {"comment": "Thanks!"})

    def test_the_name_is_rebuilt_when_the_review_has_none_saved(self):
        self.assertEqual(replies.review_name({**ROW, "name": None}), "accounts/1/locations/2/reviews/abc")

    def test_busy_or_unreachable_means_try_again_later(self):
        self.assertEqual(self.post(429)[0][0], "retry")
        self.assertEqual(self.post(503)[0][0], "retry")
        self.assertEqual(self.post(exc=requests.ConnectionError())[0][0], "retry")

    def test_a_refusal_is_shown_as_failed_and_not_retried(self):
        (outcome, msg), _ = self.post(403, {"error": {"message": "The caller does not have permission"}})
        self.assertEqual(outcome, "failed")
        self.assertIn("403", msg)
        self.assertIn("does not have permission", msg)

    def test_an_error_after_the_request_left_is_never_retried(self):
        self.assertEqual(self.post(exc=requests.exceptions.ReadTimeout())[0][0], "failed")


class Marking(unittest.TestCase):
    def mark(self, outcome):
        cur = mock.MagicMock()
        replies._mark(cur, 5, 9, outcome, "boom")
        return [c.args[0] for c in cur.execute.call_args_list]

    def test_ok_publishes_the_reply_and_marks_the_review_replied(self):
        sql = self.mark("ok")
        self.assertIn("'published'", sql[0])
        self.assertIn("reply_status = 'replied'", sql[1])

    def test_retry_puts_it_back_in_the_queue(self):
        self.assertIn("'approved'", self.mark("retry")[0])

    def test_failed_keeps_the_error(self):
        self.assertIn("'failed'", self.mark("failed")[0])


if __name__ == "__main__":
    unittest.main()
