"""The emailed dining report, asked for every mapped outlet (made-up ids). Run from collector/:
    ../.venv/bin/python -m unittest tests.test_dining_report
"""

import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato import dining_payouts as job  # noqa: E402

YESTERDAY = datetime.now(job.IST).date() - timedelta(days=1)


def report(outlets, bills, start, end):
    """A file laid out like Zomato's: period on Summary, outlets from row 6, bill headings on row 7."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append([])
    ws.append([None, "Multi-outlet Report Summary - Zomato Dining"])
    ws.append([None, "Report period", f"{start} - {end}"])
    ws = wb.create_sheet("Outlet info")
    for _ in range(5):
        ws.append(["x"])
    ws.append([None, "Res id", "Restaurant name"])
    for r in outlets:
        ws.append([None, r, "Name"])
    ws = wb.create_sheet(job.SHEET)
    for _ in range(6):
        ws.append(["x"])
    ws.append(["S.no.", "Transaction ID", "Date and time", "Type", "Res. ID", "Bill Amount", "Instant discount"])
    for n, (res, at, amount) in enumerate(bills, 1):
        ws.append([n, f"T{n}", at, "sale", res, amount, 10])
    path = os.path.join(tempfile.mkdtemp(), "report.xlsx")
    wb.save(path)
    return path


class Reading(unittest.TestCase):
    def test_outlets_period_and_indian_time(self):
        f = report(["11", "22"], [("11", "2026-11-19 16:55:30", 1254)], "2026-11-10", "2026-11-18")
        self.assertEqual(job.report_outlets(f), {"11", "22"})
        self.assertEqual(job.report_period(f), (date(2026, 11, 10), date(2026, 11, 18)))
        self.assertEqual(job.parse_report(f)[0]["occurred_at"].isoformat(), "2026-11-19T16:55:30+05:30")


class Answer:
    def __init__(self, status, body=None):
        self.status_code, self.body, self.text = status, body, str(body)

    def json(self):
        if self.body is None:
            raise ValueError
        return self.body


class Answers(unittest.TestCase):
    def test_outlets_of_the_login(self):
        body = {"filters": [{"filter_key": "date"}, {"filter_key": "entity", "sub_filters": [
            {"filter_key": "city", "entities": [{"res_id": [9]}]}, {"filter_key": "res_id", "entities": [{"res_id": [11]}, {"res_id": ["22"]}, {"res_id": []}]}]}]}
        with mock.patch.object(job.requests, "get", return_value=Answer(200, body)):
            self.assertEqual(job.login_outlets({}, "11"), {"11", "22"})

    def test_blocks_and_dead_logins_are_told_apart(self):
        for resp, error in ((Answer(401), job.SessionOver), (Answer(403), job.Blocked), (Answer(429), job.Blocked), (Answer(200), job.Blocked)):
            with self.assertRaises(error):
                job._answer(resp)
        self.assertEqual(job._answer(Answer(502)), {})


class Mailbox(unittest.TestCase):
    LOGIN = {"ZOMATO_MAIN_EMAIL": "login@x", "ZOMATO_MAIN_IMAP_PASSWORD": "p", "ZOMATO_IMAP_HOST": "mail.x", "ZOMATO_IMAP_PORT": "994"}

    def test_the_login_mailbox_unless_another_is_set(self):
        with mock.patch.dict(os.environ, self.LOGIN, clear=True):
            self.assertEqual(job._mailbox("main"), ("login@x", "p", "mail.x", 994))
        with mock.patch.dict(os.environ, {**self.LOGIN, "DINING_REPORT_EMAIL": "other@x", "DINING_REPORT_PASSWORD": "q"}, clear=True):
            self.assertEqual(job._mailbox("main"), ("other@x", "q", "imap.secureserver.net", 993))
        with mock.patch.dict(os.environ, {}, clear=True), self.assertRaises(job.ConfigError):
            job._mailbox("main")


class Daily(unittest.TestCase):
    def run_job(self, stores, files=(), has=("11", "22"), already=(), late=(), asks=True, accounts=("main",)):
        saved, reads = [], []
        outlets = mock.Mock(side_effect=has) if isinstance(has, Exception) else mock.Mock(return_value=set(has))
        trigger = mock.Mock(side_effect=asks) if isinstance(asks, Exception) else mock.Mock(return_value=asks)
        mails = mock.Mock(side_effect=lambda since, expected, **kw: list(late) if kw.get("tries") == 1 else list(files))
        with mock.patch.multiple(job, _pause=lambda: None, require_env=mock.DEFAULT, trigger=trigger, login_outlets=outlets, _mailbox=lambda a: ("a", "b", "c", 993),
                                 _stores=lambda a: stores, _cookies=lambda c: {}, _already_read=lambda d: set(already), db=mock.MagicMock(), alerts=mock.DEFAULT,
                                 fetch_reports=mails, save=lambda rows, only: saved.extend(rows) or len(rows), save_ads=lambda *a: 0,
                                 save_reads=lambda *a: reads.append(a)) as m, mock.patch.dict(os.environ, {"ONLY_RES_IDS": "", "BACKFILL_FROM": "", "BACKFILL_TO": ""}):
            ok = job.run_all(list(accounts))
            incidents = [c.args[0] for c in m["alerts"].incident.call_args_list]
        return ok, saved, reads, incidents, outlets, trigger

    def test_two_requests_for_every_outlet(self):
        start = YESTERDAY + timedelta(days=1 - job.LOOKBACK_DAYS)
        f = report(["11", "22"], [("11", f"{YESTERDAY} 21:00:00", 500)], start, YESTERDAY)
        ok, saved, reads, incidents, outlets, trigger = self.run_job({"main": ["11", "22"]}, [f])
        self.assertEqual((ok, len(saved), incidents), (True, 1, []))
        self.assertEqual(reads, [({"11", "22"}, start, YESTERDAY)])  # 22 had no bill, and that is known
        self.assertEqual((outlets.call_count, trigger.call_count), (1, 1))
        self.assertEqual(trigger.call_args.args[1:4], (["11", "22"], str(start), str(YESTERDAY)))

    def test_nothing_is_asked_when_yesterday_is_there(self):
        ok, *_, outlets, trigger = self.run_job({"main": ["11", "22"]}, already=["11", "22"])
        self.assertEqual((ok, outlets.call_count, trigger.call_count), (True, 0, 0))

    def test_a_late_mail_is_used_instead_of_asking_again(self):
        f = report(["11", "22"], [], YESTERDAY, YESTERDAY)
        ok, *_, outlets, trigger = self.run_job({"main": ["11", "22"]}, late=[f])
        self.assertEqual((ok, outlets.call_count, trigger.call_count), (True, 0, 0))

    def test_only_outlets_still_missing_are_asked(self):
        f = report(["22"], [], YESTERDAY, YESTERDAY)
        ok, *_, trigger = self.run_job({"main": ["11", "22"]}, [f], already=["11"])
        self.assertEqual((ok, trigger.call_args.args[1]), (True, ["22"]))

    def test_outlets_the_login_does_not_have_are_left_out(self):
        f = report(["11"], [], YESTERDAY, YESTERDAY)
        ok, _, _, incidents, _, trigger = self.run_job({"main": ["11", "99"]}, [f], has=["11"])
        self.assertEqual((ok, incidents, trigger.call_args.args[1]), (True, [], ["11"]))

    def test_a_block_stops_every_login(self):
        ok, _, _, incidents, outlets, trigger = self.run_job({"main": ["11"], "second": ["22"]}, has=job.Blocked("429"), accounts=("main", "second"))
        self.assertEqual((ok, incidents, outlets.call_count, trigger.call_count), (False, ["Zomato is refusing the dining report"], 1, 0))

    def test_a_failed_request_is_not_repeated(self):
        ok, *_, trigger = self.run_job({"main": ["11"]}, asks=job.requests.Timeout())
        self.assertEqual((ok, trigger.call_count), (False, 1))

    def test_a_dead_login_is_reported(self):
        ok, _, _, incidents, _, trigger = self.run_job({"main": ["11"]}, has=job.SessionOver("over"))
        self.assertEqual((ok, incidents, trigger.call_count), (False, ["Zomato session expired: main"], 0))

    def test_an_outlet_whose_report_did_not_come_is_said(self):
        f = report(["11"], [], YESTERDAY, YESTERDAY)
        ok, _, reads, incidents, *_ = self.run_job({"main": ["11", "22"]}, [f])
        self.assertEqual((ok, incidents, reads), (False, ["Zomato dining report not received"], [({"11"}, YESTERDAY, YESTERDAY)]))

    def test_today_is_never_noted_as_read(self):
        f = report(["11"], [], YESTERDAY, YESTERDAY + timedelta(days=1))
        self.assertEqual(self.run_job({"main": ["11"]}, [f])[2], [({"11"}, YESTERDAY, YESTERDAY)])


if __name__ == "__main__":
    unittest.main()
