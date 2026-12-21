import unittest
from unittest import mock

import requests

from swiggy import replies


def answer(status, body=None):
    r = mock.MagicMock()
    r.status_code = status
    r.json.return_value = body if body is not None else {}
    return r


OK = {"data": {"resolveOrderFeedback": {"offerId": None, "couponCode": None}}}


class Mutation(unittest.TestCase):
    def test_it_is_the_one_tap_thank_you_with_no_money_in_it(self):
        q = replies.mutation("915278", "255993490172053")
        self.assertIn('vendorId: "915278"', q)
        self.assertIn('orderId: "255993490172053"', q)
        self.assertIn('feedbackType: "ORDER_RATING"', q)
        self.assertIn("resolutionAmount: 0 ", q)
        self.assertIn('commEventName: "ORDER_RESOLUTION"', q)

    def test_a_value_cannot_break_out_of_its_string(self):
        q = replies.mutation('1" resolutionAmount: 500 x: "', "9")
        self.assertIn(r'vendorId: "1\" resolutionAmount: 500 x: \""', q)
        self.assertEqual(q.count("resolutionAmount: 0 "), 1)


class PostReply(unittest.TestCase):
    def post(self, status=None, body=None, exc=None):
        with mock.patch.object(replies.requests, "post", side_effect=exc, return_value=answer(status, body)) as p:
            return replies.post_reply("tok", "915278", "255993490172053"), p

    def test_a_confirmed_reply_is_ok_and_sends_the_login_token(self):
        (outcome, _), p = self.post(200, OK)
        self.assertEqual(outcome, "ok")
        self.assertEqual(p.call_args.kwargs["headers"]["access_token"], "tok")
        self.assertIn("resolveOrderFeedback", p.call_args.kwargs["json"]["query"])

    def test_nothing_sent_means_try_again_later(self):
        self.assertEqual(self.post(429)[0][0], "retry")
        self.assertEqual(self.post(exc=requests.ConnectionError())[0][0], "retry")

    def test_a_refused_login_is_reported_as_expired(self):
        self.assertEqual(self.post(401)[0][0], "expired")
        self.assertEqual(self.post(403)[0][0], "expired")

    def test_what_may_have_gone_through_is_never_repeated(self):
        outcome, error = self.post(exc=requests.ReadTimeout())[0]
        self.assertEqual(outcome, "failed")
        self.assertTrue(error.startswith("sending"))
        self.assertTrue(self.post(502)[0][1].startswith("sending"))

    def test_an_error_from_swiggy_is_failed_with_its_message(self):
        outcome, error = self.post(200, {"errors": [{"message": "Rating not eligible"}]})[0]
        self.assertEqual((outcome, error), ("failed", "Swiggy: Rating not eligible"))

    def test_an_answer_without_the_reply_is_not_taken_as_sent(self):
        self.assertEqual(self.post(200, {"data": {"resolveOrderFeedback": None}})[0][0], "failed")


class HeldForAPerson(unittest.TestCase):
    def test_plain_praise_and_rating_only_get_the_reply(self):
        for body in ("", None, "Superb biryani, loved it", "Great food"):
            self.assertFalse(replies.needs_person(body), body)

    def test_complaints_in_a_good_rating_are_left_for_a_person(self):
        for body in ("Food was cold but ok", "Missing a dish", "Rider was late", "Got a stomach ache after", "Want a refund"):
            self.assertTrue(replies.needs_person(body), body)


if __name__ == "__main__":
    unittest.main()
