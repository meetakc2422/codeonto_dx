"""The emailed dining report, asked for every mapped outlet (made-up ids). Run from collector/:
    ../.venv/bin/python -m unittest tests.test_dining_report
"""

import os
import sys
import tempfile
import time
import unittest
from datetime import date, datetime, timedelta
from email.message import EmailMessage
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


class Saving(unittest.TestCase):
    AT = datetime(2026, 11, 8, 2, 0, tzinfo=job.IST)

    def line(self, amount, kind="sale", type="Walk-in & Pay", at=AT):
        return {**{c: None for c in job.COLS}, "res_id": "1", "transaction_id": "T", "kind": kind, "transaction_type": type, "occurred_at": at, "bill_amount": amount}

    def save(self, rows):
        cur = mock.MagicMock()
        cur.fetchall.return_value = []
        with mock.patch.object(job, "db") as db, mock.patch.object(job, "alerts") as alerts:
            db.transaction.return_value.__enter__.return_value = cur
            n = job.save(rows)
        return n, alerts.incident.called

    def test_lines_that_share_a_bill_number_are_all_kept(self):
        self.assertEqual(self.save([self.line(500), self.line(-500, kind="refund"), self.line(300, type="Table reservation & Pay"),
                                    self.line(200, at=self.AT + timedelta(minutes=2))]), (4, False))

    def test_a_repeated_line_is_saved_once_and_an_unclear_one_is_said(self):
        self.assertEqual(self.save([self.line(500), self.line(500)]), (1, False))
        self.assertEqual(self.save([self.line(500), self.line(700)]), (1, True))
        self.assertEqual(self.save([self.line(500, at=None)]), (0, True))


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


class Inbox(unittest.TestCase):
    def test_only_a_mail_of_this_request_is_read(self):
        asked = datetime.now(job.IST).replace(microsecond=0)
        def mail(name, minutes):
            m = EmailMessage()
            m["Subject"], m["Date"] = job.SUBJECT, asked + timedelta(minutes=minutes)
            m.add_attachment(b"x", maintype="application", subtype="octet-stream", filename=name)
            return m.as_bytes()
        inbox = {b"1": mail("old.xlsx", -13), b"2": mail("just_before.xlsx", -3), b"3": mail("fresh.xlsx", 1)}
        imap = mock.Mock(search=lambda *a: ("OK", [b" ".join(inbox)]), fetch=lambda eid, what: ("OK", [(None, inbox[eid])]))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(job.imaplib, "IMAP4_SSL", return_value=imap), \
                mock.patch.object(job, "_mailbox", return_value=("a", "b", "c", 993)), mock.patch.object(job, "__file__", os.path.join(tmp, "zomato", "x.py")):
            files = job.fetch_reports(asked, expected=1, tries=1)
        self.assertEqual([os.path.basename(f) for f in files], ["fresh.xlsx"])


class Daily(unittest.TestCase):
    def run_job(self, stores, files=(), has=("11", "22"), already=(), asks=True, accounts=("main",), ads=None, last=None):
        self.notes = []
        saved, reads = [], []
        outlets = mock.Mock(side_effect=has) if isinstance(has, Exception) else mock.Mock(return_value=set(has))
        trigger = mock.Mock(side_effect=asks) if isinstance(asks, Exception) else mock.Mock(return_value=asks)
        mails = mock.Mock(return_value=list(files))
        with mock.patch.multiple(job, _pause=lambda: None, require_env=mock.DEFAULT, trigger=trigger, login_outlets=outlets, _mailbox=lambda a: ("a", "b", "c", 993),
                                 _stores=lambda a: stores, _cookies=lambda c: {}, _already_read=lambda d: set(already), _last_ask=lambda: last or {}, _note_ask=lambda **k: self.notes.append(k), db=mock.MagicMock(), alerts=mock.DEFAULT,
                                 fetch_reports=mails, save=lambda rows, only: saved.extend(rows) or len(rows), save_ads=mock.Mock(side_effect=ads, return_value=0),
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

    def test_ad_lines_that_fail_do_not_hold_back_the_bills(self):
        f = report(["11"], [("11", f"{YESTERDAY} 21:00:00", 500)], YESTERDAY, YESTERDAY)
        ok, saved, reads, incidents, *_ = self.run_job({"main": ["11"]}, [f], ads=ValueError("too long"))
        self.assertEqual((ok, len(saved), len(reads), incidents), (True, 1, 1, ["Zomato dining ad lines not saved"]))

    def test_nothing_is_asked_when_yesterday_is_there(self):
        ok, *_, outlets, trigger = self.run_job({"main": ["11", "22"]}, already=["11", "22"])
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

    def test_a_report_that_did_not_come_is_said(self):
        ok, _, reads, incidents, *_ = self.run_job({"main": ["11", "22"]}, [])
        self.assertEqual((ok, incidents, reads), (False, ["Zomato dining report not received"], []))

    def test_an_outlet_zomato_left_out_is_not_asked_again_that_day_nor_called_read(self):
        f = report(["11"], [], YESTERDAY, YESTERDAY)
        ok, _, reads, incidents, *_ = self.run_job({"main": ["11", "22"]}, [f])
        self.assertEqual((ok, incidents, reads), (True, [], [({"11"}, YESTERDAY, YESTERDAY)]))
        self.assertEqual(self.notes[-1]["unlisted"], ["22"])
        ok, *_, trigger = self.run_job({"main": ["11", "22"]}, already=["11"], last={**self.notes[-1], "at": 0})
        self.assertEqual((ok, trigger.call_count), (True, 0))
        *_, trigger = self.run_job({"main": ["11", "22"]}, already=["11"], last={"day": "2026-01-01", "unlisted": ["22"], "at": 0})
        self.assertEqual(trigger.call_args.args[1], ["22"])  # another day: asked for again

    def test_zomato_is_never_asked_twice_in_a_row(self):
        ok, *_, outlets, trigger = self.run_job({"main": ["11"]}, last={"at": time.time() - 60, "day": str(YESTERDAY), "unlisted": []})
        self.assertEqual((ok, outlets.call_count, trigger.call_count), (True, 0, 0))

    def test_the_ask_is_noted_even_when_blocked(self):
        self.run_job({"main": ["11"]}, has=job.Blocked("429"))
        self.assertEqual(self.notes[0]["day"], str(YESTERDAY))

    def test_today_is_never_noted_as_read(self):
        f = report(["11"], [], YESTERDAY, YESTERDAY + timedelta(days=1))
        self.assertEqual(self.run_job({"main": ["11"]}, [f])[2], [({"11"}, YESTERDAY, YESTERDAY)])


if __name__ == "__main__":
    unittest.main()
