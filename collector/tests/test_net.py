"""Rate limits are waited out and retried, and one that is not got past is loud, never quiet."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests  # noqa: E402

from core import net  # noqa: E402


class Answer:
    def __init__(self, status: int, headers: dict | None = None):
        self.status_code, self.headers = status, headers or {}


def answers(*statuses):
    """A fake requests.get that answers these statuses in turn, and records what it was asked."""
    calls = []
    queue = list(statuses)

    def get(url, **kw):
        calls.append(url)
        s = queue.pop(0)
        if isinstance(s, Exception):
            raise s
        return s if isinstance(s, Answer) else Answer(s)

    return get, calls


class Send(unittest.TestCase):
    def setUp(self):
        net.reset()
        self.addCleanup(net.reset)
        self.waits = []
        patches = [mock.patch.object(net, "_sleep", self.waits.append),
                   mock.patch.dict("os.environ", {"RETRY_WAITS": "0.5,15,45", "RATE_LIMIT_WAITS": "30,90", "RATE_LIMIT_BLOCK_MIN": "10"})]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_a_rate_limit_is_waited_out_and_asked_again(self):
        get, calls = answers(429, 200)
        with mock.patch("requests.get", get), self.assertLogs("collector", "WARNING") as logs:
            resp = net.get("https://api.zomato.com/x", "zomato test")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.waits, [0.5, 30])
        self.assertIn("RATE LIMIT zomato test", logs.output[0])
        self.assertEqual(net.take_gave_up(), ([], 1))  # got past: counted, not a failure

    def test_retry_after_is_honoured(self):
        get, _ = answers(Answer(429, {"Retry-After": "7"}), 200)
        with mock.patch("requests.get", get), self.assertLogs("collector", "WARNING"):
            net.get("https://api.zomato.com/x", "zomato test")
        self.assertEqual(self.waits, [0.5, 7])

    def test_still_refused_after_every_wait_raises_and_is_recorded(self):
        get, calls = answers(429, 429, 429)
        with mock.patch("requests.get", get), self.assertLogs("collector", "WARNING") as logs:
            with self.assertRaises(net.RateLimited) as caught:
                net.get("https://api.zomato.com/x", "zomato item sales")
        self.assertEqual(len(calls), 3)
        self.assertEqual(caught.exception.platform, "zomato")
        self.assertTrue(any("ERROR" in line and "still answered 429" in line for line in logs.output))
        gave_up, seen = net.take_gave_up()
        self.assertEqual((len(gave_up), seen), (1, 3))
        self.assertEqual(gave_up[0]["what"], "zomato item sales")

    def test_after_giving_up_the_platform_is_left_alone_but_others_are_not(self):
        get, calls = answers(429, 429, 429, 200)
        with mock.patch("requests.get", get), self.assertLogs("collector", "WARNING"):
            with self.assertRaises(net.RateLimited):
                net.get("https://api.zomato.com/x", "zomato a")
            with self.assertRaises(net.RateLimited):
                net.get("https://api.zomato.com/y", "zomato b")  # not even asked
            self.assertEqual(net.get("https://partner.swiggy.com/z", "swiggy c").status_code, 200)
        self.assertEqual(len(calls), 4)
        self.assertEqual([g["what"] for g in net.take_gave_up()[0]], ["zomato a", "zomato b"])

    def test_server_errors_are_retried_then_returned(self):
        get, calls = answers(503, 502, 500)
        with mock.patch("requests.get", get), self.assertLogs("collector", "WARNING"):
            resp = net.get("https://api.zomato.com/x", "zomato test")
        self.assertEqual((resp.status_code, len(calls)), (500, 3))
        self.assertEqual(net.take_gave_up(), ([], 0))

    def test_a_dropped_connection_is_retried(self):
        get, calls = answers(requests.ConnectionError("reset"), 200)
        with mock.patch("requests.get", get), self.assertLogs("collector", "WARNING"):
            self.assertEqual(net.get("https://api.zomato.com/x", "zomato test").status_code, 200)
        self.assertEqual(len(calls), 2)

    def test_a_refused_login_is_returned_at_once(self):
        get, calls = answers(403)
        with mock.patch("requests.get", get):
            self.assertEqual(net.get("https://api.zomato.com/x", "zomato test").status_code, 403)
        self.assertEqual(len(calls), 1)

    def test_a_session_object_is_used_when_given(self):
        session = mock.Mock()
        session.get.return_value = Answer(200)
        net.get("https://mybusiness.googleapis.com/x", "google test", session=session, params={"a": 1})
        session.get.assert_called_once()
        self.assertEqual(session.get.call_args.kwargs["params"], {"a": 1})


class RunReport(unittest.TestCase):
    def setUp(self):
        net.reset()
        self.addCleanup(net.reset)

    def test_a_rate_limit_not_got_past_sends_one_loud_mail_naming_the_job(self):
        import run

        net._gave_up.append({"platform": "zomato", "what": "zomato item sales", "message": "still answered 429"})
        net._seen_429["count"] = 4
        with mock.patch("core.alerts.incident") as incident, self.assertLogs("collector", "ERROR"):
            self.assertTrue(run._rate_limit_report("zomato item_sales"))
        kind = incident.call_args.args[0]
        self.assertEqual(kind, "Zomato rate limit (429): zomato item_sales")
        self.assertEqual(net.take_gave_up(), ([], 0))

    def test_rate_limits_that_were_waited_out_send_nothing(self):
        import run

        net._seen_429["count"] = 2
        with mock.patch("core.alerts.incident") as incident:
            self.assertFalse(run._rate_limit_report("zomato reviews"))
        incident.assert_not_called()

    def test_exit_code_says_rate_limited(self):
        import run

        self.assertEqual(run._exit_code(False, rate_limited=True), 3)
        self.assertEqual(run._exit_code(True), 0)


if __name__ == "__main__":
    unittest.main()
