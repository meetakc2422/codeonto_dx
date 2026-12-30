"""Zomato dining payouts -> dining_payout_transactions.

Zomato builds the dining payout statement as an Excel report and emails it, so this job has three steps:
  1. ask Zomato (merchant web login) to email the "Consolidated payout report" for some outlets and dates,
  2. wait for the email in the mailbox the report is sent to, and download the attachment,
  3. read its "Transactions summary" sheet and save one row per bill.

Run:  python run.py zomato dining_payouts --account codeonto
      Every day, for every mapped Zomato id marked as dining: the bills of the last DINING_REPORT_LOOKBACK_DAYS days (default 10) up to
      yesterday, which is where the daily dining sales come from. What was read for which outlet is kept in dining_report_reads, so a
      day without bills can be told from a day not read.
      python run.py zomato dining_payouts --account codeonto --res-id 111,222 --start 2026-07-01 --end 2026-11-18
      A long range is split into windows of DINING_REPORT_DAYS (default 92, about a quarter), one email per window.
Load a report you already have, without asking Zomato again:
      python -m zomato.dining_payouts load path/to/Consolidated_payout_report.xlsx [--res-id 111,222]
      python -m zomato.dining_payouts fetch --minutes 60 --res-id 111,222     (reports already emailed, not asked again)

.env (collector):
    Nothing new: the report goes to the login's own mailbox, ZOMATO_CODEONTO_EMAIL / ZOMATO_CODEONTO_IMAP_PASSWORD (as zomato.session uses it).
    Only to send it somewhere else: DINING_REPORT_EMAIL and DINING_REPORT_PASSWORD (both), and DINING_REPORT_IMAP_HOST.
"""

import email
import imaplib
import json
import os
import random
import re
import sys
import tempfile
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.header import decode_header
from email.utils import parsedate_to_datetime

import requests

from core import alerts, config as cfg, db
from core.common import ConfigError, log, require_env

from .outlets import _cookies

SITE = cfg.text("ZOMATO_ORIGIN", "https://www.zomato.com")
GENERATE_URL = cfg.text("ZOMATO_DINING_REPORT_URL", "https://api.zomato.com/dining-gw/merchant/web/payouts/soa-report/multi-outlet/generate?service_type=dine_out")
FILTERS_URL = cfg.text("ZOMATO_DINING_OUTLETS_URL", f"{SITE}/dining-gw/merchant/web/filters/get")
SUBJECT = "Consolidated payout report"
WINDOW_DAYS = cfg.integer("DINING_REPORT_DAYS", 92)
LOOKBACK_DAYS = cfg.integer("DINING_REPORT_LOOKBACK_DAYS", 10)
OUTLETS_PER_REPORT = cfg.integer("DINING_REPORT_OUTLETS", 500)
ASK_PAUSE_SEC = cfg.numbers("DINING_REPORT_PAUSE_SEC", "10,20")
IST = timezone(timedelta(hours=5, minutes=30))
ASK_AGAIN_MIN = cfg.integer("DINING_REPORT_ASK_AGAIN_MIN", 120)  # the scheduled run never asks Zomato twice within this time
LAST_ASK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports", "last_dining_ask.json")
MAX_AGE_SEC = 120  # a mail may be stamped this long before our request (clocks differ); anything older is not read
INFO_SHEET, INFO_HEADER = "Outlet info", "res id"
SHEET = "Transactions summary"
HEADER_ROW = 7  # the column names sit on the 7th row of the sheet


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


# ---- reading the Excel ------------------------------------------------------------------------------------------

def _num(v):
    if v is None or str(v).strip() in ("", "-"):
        return None
    try:
        return Decimal(str(v).replace(",", "").strip())
    except InvalidOperation:
        return None


def _str(v) -> str:
    s = "" if v is None else str(v).strip()
    return "" if s == "-" else s


def _id(v) -> str:
    s = _str(v)
    return s[:-2] if s.endswith(".0") else s


def _when(v):
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(v).strip(), fmt)
        except ValueError:
            continue
    return None


def _ist(v):
    """A bill's time: the report writes Indian time without saying so, and the database may think in another zone."""
    at = _when(v)
    return at.replace(tzinfo=IST) if at and at.tzinfo is None else at


def report_outlets(path: str) -> set[str]:
    """The Zomato ids a report covers (its 'Outlet info' sheet): an outlet without a single bill is listed there too."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    out, col = set(), None
    for row in wb[INFO_SHEET].iter_rows(values_only=True) if INFO_SHEET in wb.sheetnames else ():
        names = [_str(c).lower() for c in row]
        if col is None:
            col = names.index(INFO_HEADER) if INFO_HEADER in names else None
        elif len(row) > col and _id(row[col]).isdigit():
            out.add(_id(row[col]))
    wb.close()
    return out


def report_counts(path: str) -> str:
    """How many outlets the report says were selected, next to how many it lists."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    rows = wb["Summary"].iter_rows(values_only=True, max_row=10) if "Summary" in wb.sheetnames else ()
    said = next((_id(c) for row in rows if any("outlets selected" in _str(x).lower() for x in row) for c in row if _id(c).isdigit()), "?")
    wb.close()
    return f"{said} outlets selected, {len(report_outlets(path))} listed"


def report_period(path: str) -> tuple[date, date] | None:
    """The dates a report was asked for ('Report period' on its Summary sheet, 2026-10-21 - 2026-11-18)."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    found = None
    for row in wb["Summary"].iter_rows(values_only=True, max_row=10) if "Summary" in wb.sheetnames else ():
        m = re.search(r"(\d{4}-\d{2}-\d{2}) - (\d{4}-\d{2}-\d{2})", " ".join(_str(c) for c in row)) if any("report period" in _str(c).lower() for c in row) else None
        if m:
            found = date.fromisoformat(m[1]), date.fromisoformat(m[2])
            break
    wb.close()
    return found


def parse_report(path: str) -> list[dict]:
    """One dict per bill from the report's 'Transactions summary' sheet."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    if SHEET not in wb.sheetnames:
        raise ConfigError(f"{os.path.basename(path)} has no '{SHEET}' sheet (it has: {', '.join(wb.sheetnames)})")
    rows = wb[SHEET].iter_rows(values_only=True)
    names = None
    out = []
    for n, row in enumerate(rows, 1):
        if n < HEADER_ROW:
            continue
        if n == HEADER_ROW:
            names = [_str(c).lower() for c in row]
            continue
        r = dict(zip(names, row))
        tx, rid = _id(r.get("transaction id")), _id(r.get("res. id"))
        if not tx or not rid or r.get("s.no.") in (None, ""):
            continue
        out.append({
            "res_id": rid, "transaction_id": tx, "occurred_at": _ist(r.get("date and time")),
            "transaction_type": _str(r.get("transaction type")), "kind": _str(r.get("type")),
            "bill_amount": _num(r.get("bill amount")), "cover_charge": _num(r.get("cover charge")),
            "discount_type": _str(r.get("discount type")), "instant_discount": _num(r.get("instant discount")),
            "promo_share": _num(r.get("promo share")), "commissionable_amount": _num(r.get("commissionable amount")),
            "commission_pct": _num(r.get("commission %")), "commission_amount": _num(r.get("commission amount")),
            "tax_on_commission": _num(r.get("tax on commission")), "tips": _num(r.get("tips")),
            "adjustment_type": _str(r.get("adjustment type")), "adjustment": _num(r.get("adjustment")),
            "net_receivable": _num(r.get("net receivable")), "settlement_status": _str(r.get("settlement status")),
            "settlement_date": (_when(r.get("settlement date")) or None) and _when(r.get("settlement date")).date(),
            "utr_number": _str(r.get("utr number / reference id")), "remarks": _str(r.get("remarks")),
        })
    wb.close()
    return out


ADS_SHEET, ADS_HEADER_ROW = "Additions & deductions", 4


def parse_ads(path: str) -> list[dict]:
    """Ad charges and credits from the report's 'Additions & deductions' sheet (empty list if the sheet is missing)."""
    from openpyxl import load_workbook

    wb = load_workbook(path, read_only=True, data_only=True)
    if ADS_SHEET not in wb.sheetnames:
        wb.close()
        return []
    out, names = [], None
    for n, row in enumerate(wb[ADS_SHEET].iter_rows(values_only=True), 1):
        if n < ADS_HEADER_ROW:
            continue
        if n == ADS_HEADER_ROW:
            names = [_str(c).lower() for c in row]
            continue
        r = dict(zip(names, row))
        rid, amount = _id(r.get("res id")), _num(r.get("amount"))
        if not rid or amount is None or r.get("s.no.") in (None, ""):
            continue
        when = _when(r.get("date"))
        out.append({"res_id": rid, "kind": _str(r.get("type")).upper(), "campaign_id": _id(r.get("campaign id")), "order_id": _str(r.get("order id")),
                    "line_date": when.date() if when else None, "settlement_status": _str(r.get("settlement status")),
                    "utr_number": _str(r.get("utr number / reference id")) or _str(r.get("utr number / reference")), "amount": amount})
    wb.close()
    return out


AD_COLS = ["res_id", "kind", "campaign_id", "order_id", "line_date", "settlement_status", "utr_number", "amount"]


def save_ads(rows: list[dict], only: set[str] | None = None) -> int:
    if only:
        rows = [r for r in rows if r["res_id"] in only]
    unique = {(r["res_id"], r["kind"], r["campaign_id"], r["order_id"], r["line_date"], r["amount"]): r for r in rows}
    if not unique:
        return 0
    with db.transaction() as cur:
        cur.execute("SELECT zomato_res_id AS res_id, id FROM brand_outlets WHERE zomato_res_id IS NOT NULL")
        outlet = {str(x["res_id"]): x["id"] for x in cur.fetchall()}
        cur.executemany(f"""INSERT INTO dining_ad_lines (outlet_id, {', '.join(AD_COLS)}, updated_at) VALUES (%s, {', '.join(['%s'] * len(AD_COLS))}, now())
                            ON CONFLICT (res_id, kind, campaign_id, order_id, line_date, amount) DO UPDATE SET outlet_id = EXCLUDED.outlet_id,
                            settlement_status = EXCLUDED.settlement_status, utr_number = EXCLUDED.utr_number, updated_at = now()""",
                        [(outlet.get(r["res_id"]), *[r[c] for c in AD_COLS]) for r in unique.values()])
    return len(unique)


COLS = ["res_id", "transaction_id", "occurred_at", "transaction_type", "kind", "bill_amount", "cover_charge", "discount_type",
        "instant_discount", "promo_share", "commissionable_amount", "commission_pct", "commission_amount", "tax_on_commission",
        "tips", "adjustment_type", "adjustment", "net_receivable", "settlement_status", "settlement_date", "utr_number", "remarks"]


KEY = ("transaction_id", "res_id", "kind", "transaction_type", "occurred_at")  # what makes a line its own: a sale and its refund share the number


def save(rows: list[dict], only: set[str] | None = None) -> int:
    """Upsert rows (only for the wanted res ids when given). Returns how many were written."""
    if only:
        rows = [r for r in rows if r["res_id"] in only]
    dated = [r for r in rows if r["occurred_at"]]
    unique = {tuple(r[k] for k in KEY): r for r in dated}  # a report can repeat a line
    lost = len(rows) - len(dated) + sum(unique[tuple(r[k] for k in KEY)]["bill_amount"] != r["bill_amount"] for r in dated)
    if lost:
        log.error("zomato dining_payouts: %d lines could not be told apart or had no date, and are not in the sales", lost)
        alerts.incident("Zomato dining report has unclear lines", f"{lost} lines had no date, or were the same bill, time and type with another amount",
                        "Open the report kept in collector/reports and compare it with the sales of those days.")
    if not unique:
        return 0
    with db.transaction() as cur:
        cur.execute("SELECT zomato_res_id AS res_id, id FROM brand_outlets WHERE zomato_res_id IS NOT NULL")
        outlet = {str(x["res_id"]): x["id"] for x in cur.fetchall()}
        # lines read before the time zone was sent along may sit 5:30 hours late: this line takes their place
        cur.executemany("""DELETE FROM dining_payout_transactions WHERE transaction_id = %s AND res_id = %s AND kind = %s AND transaction_type = %s
                           AND occurred_at = %s::timestamptz + interval '5 hours 30 minutes'""", list(unique))
        sql = f"""INSERT INTO dining_payout_transactions (outlet_id, {', '.join(COLS)}, updated_at)
                  VALUES (%s, {', '.join(['%s'] * len(COLS))}, now())
                  ON CONFLICT ({', '.join(KEY)}) DO UPDATE SET outlet_id = EXCLUDED.outlet_id,
                  {', '.join(f'{c} = EXCLUDED.{c}' for c in COLS if c not in KEY)}, updated_at = now()"""
        cur.executemany(sql, [(outlet.get(r["res_id"]), *[r[c] for c in COLS]) for r in unique.values()])
    return len(unique)


def save_reads(res_ids: set[str], start: date, end: date) -> None:
    """Note that every bill of these outlets from start to end is in the database now."""
    if not res_ids:
        return
    with db.transaction() as cur:
        cur.executemany("""INSERT INTO dining_report_reads (res_id, day, read_at) SELECT %s, d::date, now() FROM generate_series(%s::date, %s::date, '1 day') d
                           ON CONFLICT (res_id, day) DO UPDATE SET read_at = EXCLUDED.read_at""", [(r, start, end) for r in sorted(res_ids)])


# ---- asking Zomato for the report, and fetching it from the mailbox ---------------------------------------------

def _mailbox(account: str = "main") -> tuple[str, str, str, int]:
    """(address, password, mail server, port) the report is sent to: DINING_REPORT_* when set, else the login's own mailbox."""
    env = lambda *names, default="": next((v for v in (os.getenv(n, "").strip() for n in names) if v), default)  # noqa: E731
    k = account.upper()
    host, port = env(f"ZOMATO_{k}_IMAP_HOST", "ZOMATO_IMAP_HOST", default="imap.secureserver.net"), env(f"ZOMATO_{k}_IMAP_PORT", "ZOMATO_IMAP_PORT", default="993")
    user, pw = env("DINING_REPORT_EMAIL"), env("DINING_REPORT_PASSWORD")
    if user and pw:
        return user, pw, env("DINING_REPORT_IMAP_HOST", default="imap.secureserver.net"), 993
    user, pw = env(f"ZOMATO_{k}_EMAIL"), env(f"ZOMATO_{k}_IMAP_PASSWORD")
    if not user or not pw:
        raise ConfigError(f"Set ZOMATO_{k}_EMAIL and ZOMATO_{k}_IMAP_PASSWORD in the collector .env: the mailbox Zomato emails the report to")
    return user, pw, host, int(port)


class SessionOver(PermissionError):
    """Zomato no longer accepts this login's session."""


class Blocked(Exception):
    """Zomato said to slow down (429) or shut the door (403, or a web page instead of an answer): nothing more is asked in this run."""


def _headers(cookies: dict, res_id: str) -> dict:
    return {
        "Accept": "application/json, text/plain, */*", "Accept-Language": "en-US,en;q=0.9", "Origin": SITE,
        "User-Agent": cfg.user_agent(), "x-zomato-app-version": "2", "x-client-id": "zomato_web_merchant",
        "x-zomato-csrft": cookies.get("csrf", ""), "x-zomato-zdcsrf-token": cookies.get("__Host-zdcsrft", ""),
        "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items()),
        "Referer": f"{SITE}/partners/go-out/dining/payouts/consolidated-statement?resId={res_id}",
    }


def _answer(resp) -> dict:
    if resp.status_code == 401:
        raise SessionOver("Zomato session expired")
    if resp.status_code in (403, 429):
        raise Blocked(f"Zomato answered {resp.status_code}")
    try:
        body = resp.json()
    except ValueError:
        if resp.status_code >= 500:
            return {}
        raise Blocked(f"Zomato sent a web page instead of an answer ({resp.status_code})")
    return body if resp.status_code == 200 and isinstance(body, dict) else {}


def login_outlets(cookies: dict, res_id: str) -> set[str]:
    """The dining outlets this login has, in one request: the outlet picker of the partner site's payouts page."""
    resp = requests.get(FILTERS_URL, params={"res_id": res_id, "service_type": "dine_out"}, headers=_headers(cookies, res_id), timeout=cfg.http_timeout())
    out = set()
    for group in _answer(resp).get("filters") or []:
        for sub in (group.get("sub_filters") or []) if group.get("filter_key") == "entity" else []:
            for entity in (sub.get("entities") or []) if sub.get("filter_key") == "res_id" else []:
                ids = entity.get("res_id")
                out |= {_id(x) for x in (ids if isinstance(ids, list) else [ids]) if _id(x)}
    return out


def trigger(cookies: dict, res_ids: list[str], start: str, end: str, recipient: str) -> bool:
    """Ask for one report. Never repeated on a failure: Zomato may have taken the request, and repeats are what gets a login blocked."""
    body = {"res_ids": [str(r) for r in res_ids], "recipient_email_id": recipient, "start_date": start, "end_date": end, "res_id": int(res_ids[0])}
    resp = requests.post(GENERATE_URL, headers={**_headers(cookies, res_ids[0]), "Content-Type": "application/json"}, json=body, timeout=cfg.http_timeout())
    ok = _answer(resp).get("status") == "success"
    if not ok:
        log.warning("zomato dining_payouts: Zomato did not accept the %s to %s report (%s %s)", start, end, resp.status_code, resp.text[:200])
    return ok


def fetch_reports(since: datetime, expected: int, wait_sec: int = 30, tries: int = 20, account: str = "main") -> list[str]:
    """Download the report attachments that arrived after `since`. Returns file paths."""
    user, pw, host, port = _mailbox(account)
    saved, seen = [], set()
    for attempt in range(1, tries + 1):
        try:
            imap = imaplib.IMAP4_SSL(host, port)
            imap.login(user, pw)
            imap.select("INBOX")
            _, found = imap.search(None, f'(SINCE "{(since - timedelta(days=1)).strftime("%d-%b-%Y")}" SUBJECT "{SUBJECT}")')
            for eid in reversed(found[0].split()):
                if eid in seen:
                    continue
                _, data = imap.fetch(eid, "(RFC822)")
                msg = email.message_from_bytes(data[0][1])
                sent = parsedate_to_datetime(msg.get("Date"))
                if sent.timestamp() < since.timestamp() - MAX_AGE_SEC:  # an earlier report, not the one asked for now
                    continue
                seen.add(eid)
                for part in msg.walk():
                    name = part.get_filename()
                    if not name:
                        continue
                    raw, enc = decode_header(name)[0]
                    name = raw.decode(enc or "utf-8") if isinstance(raw, bytes) else raw
                    if name.lower().endswith((".xlsx", ".xls")):
                        safe = re.sub(r"[^\w.\-]", "_", name)
                        payload = part.get_payload(decode=True)
                        path = os.path.join(tempfile.mkdtemp(prefix="dining_report_"), safe)
                        with open(path, "wb") as f:
                            f.write(payload)
                        keep = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")  # a raw copy to open in Excel
                        os.makedirs(keep, exist_ok=True)
                        with open(os.path.join(keep, safe), "wb") as f:
                            f.write(payload)
                        log.info("zomato dining_payouts: kept the original report at %s", os.path.join(keep, safe))
                        saved.append(path)
            imap.logout()
        except Exception as e:
            log.warning("zomato dining_payouts: mailbox check %s/%s failed: %s", attempt, tries, e)
        if len(saved) >= expected:
            return saved
        if attempt < tries:
            time.sleep(wait_sec)
    return saved


def windows(start: date, end: date) -> list[tuple[str, str]]:
    out, s = [], start
    while s <= end:
        e = min(end, s + timedelta(days=WINDOW_DAYS - 1))
        out.append((s.isoformat(), e.isoformat()))
        s = e + timedelta(days=1)
    return out


def _stores(accounts: list[str]) -> dict[str, list[str]]:
    """{login label: [res ids]}: the outlets to ask for. Those named with --res-id go to the first login, as they always did; otherwise every
    mapped Zomato id marked as dining, with the login it was found under when that one is in this run, else the first."""
    only = cfg.only_res_ids()
    if only:
        return {accounts[0]: sorted(only)}
    out = defaultdict(list)
    with db.transaction() as cur:
        label = {db.get_account(cur, "zomato", a)["id"]: a for a in accounts}
        cur.execute("""SELECT DISTINCT bo.zomato_res_id AS res_id, z.account_id FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id
                       WHERE bo.is_active AND z.is_active AND z.is_dining ORDER BY 1""")
        for r in cur.fetchall():
            out[label.get(r["account_id"], accounts[0])].append(str(r["res_id"]))
    return dict(out)


def _already_read(day: date) -> set[str]:
    with db.transaction() as cur:
        cur.execute("SELECT res_id FROM dining_report_reads WHERE day = %s", (day,))
        return {str(r["res_id"]) for r in cur.fetchall()}


def _last_ask() -> dict:
    """What the last scheduled run left: {"at": when it asked, "day": the day it asked up to, "unlisted": outlets Zomato left out of the report}."""
    try:
        with open(LAST_ASK) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _note_ask(**what) -> None:
    os.makedirs(os.path.dirname(LAST_ASK), exist_ok=True)
    with open(LAST_ASK, "w") as f:
        json.dump(what, f)


def _take(files: list[str], wanted: set[str], end: date, today: date) -> tuple[set[str], int]:
    """Save the bills of these reports. Returns the outlets that now have every bill up to `end`, and how many bills were saved."""
    read, saved = set(), 0
    for f in files:
        rows = parse_report(f)
        n = save(rows, wanted)
        saved += n
        try:
            ads = save_ads(parse_ads(f), wanted)
        except Exception as e:  # the bills are the sales: an ad line that can't be saved must not hold them back
            ads = 0
            log.error("zomato dining_payouts: the ad lines of %s were not saved: %s: %s", os.path.basename(f), type(e).__name__, str(e)[:200])
            alerts.incident("Zomato dining ad lines not saved", f"{type(e).__name__}: {str(e)[:200]}", "The bills were saved. The payout figures after ads are missing these lines.")
        covered, period = report_outlets(f) & wanted, report_period(f)
        if period:  # noted only after its bills are saved, and never for today, which is not over
            save_reads(covered, period[0], min(period[1], today - timedelta(days=1)))
            if period[1] >= end:
                read |= covered
        log.info("zomato dining_payouts: %s (%s): %d of its %d bills and %d ad lines are for these outlets", os.path.basename(f), report_counts(f), n, len(rows), ads)
    return read, saved


def _pause() -> None:
    time.sleep(random.uniform(*ASK_PAUSE_SEC))


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    """Few requests on purpose: per login one to see its outlets and one for the report (up to OUTLETS_PER_REPORT outlets each). A later run
    the same day asks only for outlets still without yesterday (--force asks for all). Only the mail of this run's own request is read, never
    a report that was already in the inbox. A block ends the run at once."""
    require_env("CODEONTO_DATABASE_URL")
    today = datetime.now(IST).date()
    named = bool(cfg.only_res_ids())
    start, end = cfg.date_range(today - timedelta(days=150 if named else LOOKBACK_DAYS), today - timedelta(days=1))
    daily = not force and not named and not cfg.text("BACKFILL_FROM") and not cfg.text("BACKFILL_TO")
    user = _mailbox(accounts[0])[0]
    stores = _stores(accounts)
    if not stores:
        log.warning("zomato dining_payouts: no active Zomato ids marked as dining are mapped to stores")
        return True
    wanted = {r for ids in stores.values() for r in ids}
    read, saved = set(), 0
    if daily:
        read = _already_read(end) & wanted
        last = _last_ask()
        unlisted = set(last.get("unlisted") or ()) if last.get("day") == str(end) else set()
        if not wanted - read - unlisted:
            log.info("zomato dining_payouts: nothing left to ask: %d of %d outlets have their bills up to %s", len(read), len(wanted), end)
            return True
        ago = (time.time() - float(last.get("at") or 0)) / 60
        if 0 <= ago < ASK_AGAIN_MIN:  # also when Windows starts a failed task again, minute after minute
            log.warning("zomato dining_payouts: Zomato was asked %d minutes ago; not asking again before %d", ago, ASK_AGAIN_MIN)
            return True
        read |= unlisted
        _note_ask(at=time.time(), day=str(end), unlisted=sorted(unlisted))  # before the first request, so a crash counts too

    started, expected, not_ours, ok = datetime.now().astimezone(), 0, set(), True
    for account, ids in stores.items():
        ids = [r for r in ids if r not in read]
        if not ids:
            continue
        try:
            with db.transaction() as cur:
                cookies = _cookies(db.load_credentials(db.get_account(cur, "zomato", account)))
            has = login_outlets(cookies, ids[0])
            if not has:
                ok = False
                log.error("zomato dining_payouts (login %s): Zomato gave no list of outlets; nothing asked", account)
                alerts.incident(f"Zomato dining outlets not readable: {account}", "The partner site's outlet list came back empty, so no report was asked for",
                                "Check that the login opens the dining payouts page; if it does, Zomato changed the format of the list.")
                continue
            not_ours |= set(ids) - has
            ids = [r for r in ids if r in has]
            for s, e in windows(start, end) if ids else ():
                for i in range(0, len(ids), OUTLETS_PER_REPORT):
                    part = ids[i:i + OUTLETS_PER_REPORT]
                    _pause()
                    expected += trigger(cookies, part, s, e, user)
                    log.info("zomato dining_payouts: asked Zomato for %s to %s (%d outlets, login %s)", s, e, len(part), account)
        except SessionOver as e:
            ok = False
            log.error("zomato dining_payouts (login %s): %s", account, e)
            alerts.incident(f"Zomato session expired: {account}", str(e), "Run `python run.py zomato session` for this login, then run dining_payouts again.")
        except Blocked as e:
            ok = False
            log.error("zomato dining_payouts: %s; nothing more is asked in this run", e)
            alerts.incident("Zomato is refusing the dining report", str(e), "Nothing more was asked. Do not run it again by hand; the next scheduled run tries once.")
            break
        except requests.RequestException as e:
            ok = False
            log.error("zomato dining_payouts (login %s): no answer from Zomato (%s)", account, type(e).__name__)
    if not_ours:
        log.warning("zomato dining_payouts: the login does not have these outlets: %s", ", ".join(sorted(not_ours)))
    if expected:
        files = fetch_reports(started, expected, account=accounts[0])
        got, n = _take(files, wanted, end, today)
        read |= got
        saved += n
        missing = wanted - not_ours - read
        if missing and ok and len(files) >= expected:  # every report came, without these: Zomato leaves out an outlet with no bills in the dates
            log.warning("zomato dining_payouts: Zomato left these out of the report, they may have had no bills: %s", ", ".join(sorted(missing)))
            if daily:
                _note_ask(at=time.time(), day=str(end), unlisted=sorted(unlisted | missing | not_ours))
        elif missing:
            ok = False
            log.error("zomato dining_payouts: no report came for %s", ", ".join(sorted(missing)))
            alerts.incident("Zomato dining report not received", f"{len(missing)} of {len(wanted)} dining outlets have no bills up to {end}",
                            "Check that the report mails reach the mailbox (the login's own one); the next scheduled run asks once more.")
    elif wanted - not_ours - read:
        ok = False
    read -= unlisted if daily else set()
    log.info("zomato dining_payouts: %d bills saved; %d of %d outlets have their bills up to %s", saved, len(read), len(wanted), end)
    return ok


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "fetch":  # collect reports already emailed in the last N minutes, without asking Zomato again
        minutes = int(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 60
        only = {x.strip() for x in sys.argv[sys.argv.index("--res-id") + 1].split(",") if x.strip()} if "--res-id" in sys.argv else set()
        files = fetch_reports(datetime.now().astimezone() - timedelta(minutes=minutes), expected=1, tries=3)
        total = 0
        for f in files:
            n = save(parse_report(f), only or None)
            ads = save_ads(parse_ads(f), only or None)
            total += n
            print(f"{os.path.basename(f)}: saved {n} bills and {ads} ad lines")
        print(f"{len(files)} reports found, {total} bills saved")
    elif len(sys.argv) >= 3 and sys.argv[1] == "load":
        only = set()
        if "--res-id" in sys.argv:
            only = {x.strip() for x in sys.argv[sys.argv.index("--res-id") + 1].split(",") if x.strip()}
        rows = parse_report(sys.argv[2])
        print(f"{report_counts(sys.argv[2])}; {len(rows)} lines in the report; saved {save(rows, only or None)} bills and {save_ads(parse_ads(sys.argv[2]), only or None)} ad lines" + (f" for {len(only)} outlets" if only else ""))
    else:
        print("usage: python -m zomato.dining_payouts load <report.xlsx> [--res-id 111,222]")
