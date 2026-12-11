"""Zomato dining payouts from the partner site -> dining_payout_cycles, dining_cycle_orders, dining_cycle_adjustments.

For every Zomato id mapped to a store and marked as dining in the dashboard (zomato_outlets.is_dining):
  1. get-payout-cycles       the past payouts in the date range (date, amount, UTR, number of transactions)
  2. get-payout-cycle-details for each: the orders, the ad lines and any other additions / deductions
  3. get-payout-cycle-summary for each: the totals of the Payout Details panel (walk-in / prebook, discounts, commission, tax ...)
A cycle that is PAID, whose amount has not changed and whose rows added up is not read again (--force reads it anyway).
If Zomato renames or drops something this job reads, that cycle is not saved (what is already stored stays) and ops are emailed;
the same email goes out for a cycle whose money does not add up.
Only the web login is needed. The emailed Excel report (zomato.dining_payouts) is separate and has its own tables.

Run:  python run.py zomato dining_cycles                          (the last DINING_CYCLE_LOOKBACK_DAYS days)
The range is matched against the days the payout covers, and always ends yesterday at the latest.
      python run.py zomato dining_cycles --start 2026-09-01 --end 2026-11-30 --res-id 111,222
"""

import random
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import requests
from psycopg.types.json import Jsonb

from core import alerts, config as cfg, db, retry
from core.common import ConfigError, log, require_env

from .outlets import _cookies
from .payouts import money, parse_cycle_dates, parse_payout_date

BASE_URL = cfg.text("ZOMATO_DINING_PAYOUTS_URL", "https://api.zomato.com/dining-gw/merchant/web/payouts")
BUSINESS_TYPE = cfg.text("DINING_CYCLE_BUSINESS_TYPE", "RED")
LOOKBACK_DAYS = cfg.integer("DINING_CYCLE_LOOKBACK_DAYS", 30)
PACE_SEC = cfg.numbers("DINING_CYCLE_PACE_SEC", "0.8,1.8")
TOLERANCE = Decimal("1.00")  # Zomato rounds each line


class NoAccess(Exception):
    """This login can't see this store's dining payouts."""


class RateLimited(Exception):
    pass


class BadAnswer(Exception):
    """Zomato answered, but not with the data."""


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


class FormatChanged(Exception):
    """The answer no longer has what we read from it: nothing is saved from it."""


class NoCycleList(FormatChanged):
    """No pastCycles in the answer. Only a change of format when no store in the run has one."""


# keys of Zomato's answers that we cannot do without
CYCLE_KEYS = ("status", "payoutAmount", "numberOfTransactions")


# ---- reading the answers ----------------------------------------------------------------------------------------

def _iso(text) -> date | None:
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        return None


def parse_cycle(row: dict) -> dict | None:
    """One entry of payload.pastCycles."""
    payout_date = _iso(row.get("completePayoutDate")) or parse_payout_date(row.get("payoutDate"))
    if not payout_date:
        log.warning("zomato dining_cycles: a cycle without a readable payout date: %r", row.get("payoutDate"))
        return None
    period = str(row.get("timePeriod") or "")
    dates = parse_cycle_dates(period)
    if not dates:  # a one-day period: "28 Nov'26"
        one = parse_payout_date(period)
        dates = (one, one) if one else (None, None)
    return {"payout_date": payout_date, "start_date": dates[0], "end_date": dates[1],
            "status": str(row.get("status") or "").strip().upper(), "is_estimated": bool(row.get("isEstimated")),
            "payout_amount": money(row.get("payoutAmount")), "utr_number": str(row.get("utr") or "").strip().strip("-"),
            "order_count": int(row.get("numberOfTransactions") or 0), "raw": row}


def parse_order(row: dict) -> dict:
    return {"transaction_id": str(row.get("transactionId") or ""), "order_date": parse_payout_date(row.get("date")),
            "transaction_type": str(row.get("transactionType") or ""), "bill_amount": money(row.get("billAmount")),
            "commissionable_amount": money(row.get("commissionableAmount")), "commission_amount": money(row.get("commission")),
            "net_revenue": money(row.get("netRevenue")), "raw": row}


def parse_adjustment(row: dict, section: str) -> dict:
    """One ad or other line. An other line has 'details' (what it is) instead of a campaign; the whole row is kept as well."""
    return {"section": section, "kind": str(row.get("type") or "").upper(), "details": str(row.get("details") or "")[:200],
            "campaign_id": str(row.get("campaignId") or ""),
            "order_id": str(row.get("orderId") or ""), "line_date": parse_payout_date(row.get("date")),
            "utr_number": str(row.get("utr") or "").strip().strip("-"),
            "amount": money(row.get("netAmount") if row.get("netAmount") is not None else row.get("amount")), "raw": row}


def parse_details(data: dict, cycle: dict) -> dict:
    """The cycle's statement and rows, and whether they add up to its payout."""
    summary = data.get("summary") or {}
    orders = [parse_order(r) for r in data.get("orderRows") or []]
    lines = [parse_adjustment(r, "ads") for r in data.get("adsRows") or []]
    lines += [parse_adjustment(r, "other") for r in data.get("otherDeductionRows") or []]
    # the statement's own totals; when it prints none, the rows are all we have
    totals = {}
    for section, key in (("ads", "adsNetAdditionDeduction"), ("other", "otherNetAdditionDeduction")):
        value = money(summary.get(key))
        totals[section] = value if value is not None else sum((x["amount"] or 0 for x in lines if x["section"] == section), Decimal(0))
    rows_total = sum((o["net_revenue"] or 0 for o in orders), Decimal(0)) + sum((x["amount"] or 0 for x in lines), Decimal(0))
    # a carried forward cycle pays nothing: what its rows leave owing moves to a later one
    due = max(rows_total, Decimal(0)) if cycle["status"] == "CARRIED FORWARD" else rows_total
    difference = cycle["payout_amount"] - due if cycle["payout_amount"] is not None else None
    expected = int(summary.get("transactionCount") or cycle["order_count"] or 0)
    complete = len(orders) == expected and difference is not None and abs(difference) <= TOLERANCE
    return {"orders": orders, "lines": lines, "gross_total": money(summary.get("grossTotal")), "ads_net": totals["ads"],
            "other_net": totals["other"], "difference": difference, "complete": complete, "summary": summary}


def read_cycles(payload: dict) -> list[dict]:
    if "pastCycles" not in payload:
        raise NoCycleList(f"no pastCycles in the cycle list (it has: {', '.join(payload) or 'nothing'})")
    cycles = []
    for row in payload["pastCycles"] or []:
        missing = [k for k in CYCLE_KEYS if k not in row]
        cycle = None if missing else parse_cycle(row)
        if not cycle or not cycle["status"] or cycle["payout_amount"] is None:
            raise FormatChanged(f"a cycle without {', '.join(missing) or 'a readable date, status or amount'} (it has: {', '.join(row)})")
        cycles.append(cycle)
    return cycles


def check_details(data: dict, details: dict, cycle: dict) -> None:
    """Raise before saving, so rows already stored are never replaced by an answer we cannot read."""
    expected = int((data.get("summary") or {}).get("transactionCount") or cycle["order_count"] or 0)
    if expected and not details["orders"]:
        raise FormatChanged(f"{expected} transactions but no orderRows (the answer has: {', '.join(data) or 'nothing'})")
    if any(not o["transaction_id"] or o["net_revenue"] is None for o in details["orders"]):
        raise FormatChanged("an order without transactionId or netRevenue")
    if any(x["amount"] is None for x in details["lines"]):
        raise FormatChanged("an ad / other line without an amount")


def net_receivable(panel: list[dict]) -> Decimal | None:
    """Zomato's own "Net Receivable [A+B-C-D]" from the Payout Details panel, or None when the panel has none."""
    value = next((x["value"] for x in panel if x["type"] == "NET_RECEIVABLE"), None)
    return Decimal(str(value)) if value is not None else None


def settle(details: dict, cycle: dict, panel: list[dict]) -> None:
    """Check the payout against Zomato's own net receivable when the panel gives one. Re-adding the rows is not enough: when
    orders were paid early (each reversed as an ADVANCE_REVERSE line) the cycle can owe nothing, and then the ad lines it lists
    are not deducted in it, so the rows' total is short by exactly those ads although nothing is missing."""
    due = net_receivable(panel)
    if due is None or cycle["payout_amount"] is None:
        return
    if cycle["status"] == "CARRIED FORWARD":
        due = max(due, Decimal(0))
    details["difference"] = cycle["payout_amount"] - due
    expected = int((details.get("summary") or {}).get("transactionCount") or cycle["order_count"] or 0)
    details["complete"] = len(details["orders"]) == expected and abs(details["difference"]) <= TOLERANCE


def parse_summary(sections: list) -> list[dict]:
    """The Payout Details panel, with its amounts ('₹63,108.5') and counts ('49') as numbers."""
    def entry(x):
        value = money(x.get("value"))
        return {"type": str(x.get("type") or ""), "label": str(x.get("label") or ""), "value": float(value) if value is not None else None}
    return [{**entry(s), "tone": str(s.get("valueType") or ""), "items": [entry(i) for i in s.get("items") or []]} for s in sections or []]


# ---- saving -----------------------------------------------------------------------------------------------------

ORDER_COLS = ["transaction_id", "order_date", "transaction_type", "bill_amount", "commissionable_amount", "commission_amount", "net_revenue", "raw"]
LINE_COLS = ["section", "kind", "details", "campaign_id", "order_id", "line_date", "utr_number", "amount", "raw"]


def save(cur, res_id: str, outlet_id: int, cycle: dict, details: dict, now: datetime) -> None:
    """Upsert the cycle and replace its rows, so reading a cycle again never doubles anything."""
    row = {"res_id": res_id, "outlet_id": outlet_id,
           **{k: cycle[k] for k in ("payout_date", "start_date", "end_date", "status", "is_estimated", "payout_amount", "utr_number", "order_count")},
           **{k: details[k] for k in ("gross_total", "ads_net", "other_net", "difference", "complete")},
           "raw": Jsonb({"cycle": cycle["raw"], "summary": details["summary"]}), "breakdown": Jsonb(details.get("breakdown") or []),
           "fetched_at": now}
    updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in row if c not in ("res_id", "payout_date", "breakdown"))
    # an empty panel never replaces one we already have
    updates += ", breakdown = CASE WHEN EXCLUDED.breakdown = '[]'::jsonb THEN dining_payout_cycles.breakdown ELSE EXCLUDED.breakdown END"
    cur.execute(f"""INSERT INTO dining_payout_cycles ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))})
                    ON CONFLICT (res_id, payout_date) DO UPDATE SET {updates} RETURNING id""", list(row.values()))
    cycle_id = cur.fetchone()["id"]
    for table, cols, items in (("dining_cycle_orders", ORDER_COLS, details["orders"]), ("dining_cycle_adjustments", LINE_COLS, details["lines"])):
        cur.execute(f"DELETE FROM {table} WHERE cycle_id = %s", (cycle_id,))
        if items:
            cur.executemany(f"INSERT INTO {table} (cycle_id, {', '.join(cols)}) VALUES (%s, {', '.join(['%s'] * len(cols))})",
                            [[cycle_id, *[Jsonb(i[c]) if c == "raw" else i[c] for c in cols]] for i in items])


# ---- asking Zomato ----------------------------------------------------------------------------------------------

def _headers(cookies: dict) -> dict:
    return {"Accept": "application/json, text/plain, */*", "Origin": "https://www.zomato.com", "Referer": "https://www.zomato.com/",
            "User-Agent": cfg.user_agent(), "x-zomato-app-version": "2", "x-client-id": "zomato_web_merchant",
            "x-zomato-csrft": cookies.get("csrf", ""), "x-zomato-zdcsrf-token": cookies.get("__Host-zdcsrft", ""),
            "Cookie": "; ".join(f"{k}={v}" for k, v in cookies.items())}


def _get_once(path: str, cookies: dict, params: dict) -> dict:
    time.sleep(random.uniform(*PACE_SEC))
    resp = requests.get(f"{BASE_URL}/{path}", params=params, headers=_headers(cookies), timeout=cfg.http_timeout())
    if resp.status_code == 401:
        raise PermissionError("Zomato session expired; run `run.py zomato session` for this account")
    if resp.status_code == 403:
        raise NoAccess()
    if resp.status_code == 429:
        raise RateLimited("Zomato rate limit (429) on dining payouts")
    resp.raise_for_status()
    try:
        body = resp.json()
    except ValueError:
        raise PermissionError("Zomato session expired; run `run.py zomato session` for this account")
    if body.get("status") != "success":
        raise BadAnswer(f"{path}: {resp.text[:200]}")
    return body


def _get(path: str, cookies: dict, params: dict) -> dict:
    return retry.call(lambda: _get_once(path, cookies, params), f"zomato dining_cycles {path}", slow=(RateLimited,))


def fetch_cycles(cookies: dict, res_id: str, start: date, end: date) -> list[dict]:
    body = _get("get-payout-cycles", cookies, {"res_id": res_id, "service_type": "dine_out", "payout_cycle_type": "past",
                                               "business_type": BUSINESS_TYPE, "start_date": str(start), "end_date": str(end)})
    return read_cycles(body.get("payload") or {})


def fetch_details(cookies: dict, res_id: str, cycle: dict) -> dict:
    body = _get("get-payout-cycle-details", cookies, {"res_id": res_id, "payout_date": str(cycle["payout_date"]), "service_type": "dine_out"})
    data = body.get("data") or {}
    details = parse_details(data, cycle)
    check_details(data, details, cycle)
    return details


def fetch_breakdown(cookies: dict, res_id: str, cycle: dict) -> list[dict]:
    """Empty when Zomato does not answer: the orders are still saved, and the cycle is read again next run."""
    try:
        body = _get("get-payout-cycle-summary", cookies, {"res_id": res_id, "payout_date": str(cycle["payout_date"]),
                                                          "business_type": BUSINESS_TYPE, "service_type": "dine_out"})
    except (BadAnswer, requests.HTTPError) as e:
        log.warning("zomato dining_cycles %s %s: no payout summary (%s)", res_id, cycle["payout_date"], str(e)[:200])
        return []
    panel = parse_summary((body.get("payload") or {}).get("sections"))
    if not any(x["value"] is not None for x in panel):
        alerts.incident("Zomato dining payout summary changed", f"{res_id} {cycle['payout_date']}: no readable sections",
                        "The Payout Details panel is not being filled. Update collector/zomato/dining_cycles.py to the new format.")
        return []
    return panel


# ---- the job ----------------------------------------------------------------------------------------------------

def _still_works(cookies: dict, res_id: str, start: date, end: date) -> bool:
    try:
        fetch_cycles(cookies, res_id, start, end)
        return True
    except FormatChanged:  # it answered, so the login is alive
        return True
    except PermissionError:
        return False


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("zomato dining_cycles: %s", e)
        return False

    today = datetime.now(timezone(timedelta(minutes=cfg.timezone_offset_minutes()))).date()
    yesterday = today - timedelta(days=1)  # Zomato returns no cycles at all when the range ends today or later
    start, end = cfg.date_range(today - timedelta(days=LOOKBACK_DAYS), yesterday)
    end = min(end, yesterday)
    with db.transaction() as cur:
        accs = {a: db.get_account(cur, "zomato", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, z.account_id, b.name AS brand, bo.outlet_name
                       FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                       WHERE bo.is_active AND z.is_active AND z.is_dining ORDER BY bo.id""")
        stores = cfg.keep_stores(cur.fetchall())
        cur.execute("SELECT res_id, payout_date, payout_amount FROM dining_payout_cycles WHERE complete AND status = 'PAID' AND breakdown <> '[]'::jsonb")
        done = {(r["res_id"], r["payout_date"]): r["payout_amount"] for r in cur.fetchall()}
    if not stores:
        log.warning("zomato dining_cycles: no active Zomato ids marked as dining are mapped to stores")
        return True

    by_id = {a["id"]: a for a in accs.values()}
    creds = {a["id"]: _cookies(db.load_credentials(a)) for a in accs.values()}
    # an outlet found with another login's account is only asked with the logins given in this run
    default = next(iter(by_id))
    expired, tally = set(), Counter()
    worked = {}  # login -> an outlet it has read in this run
    unproven = {}  # login -> (error, outlets refused before it had read any)

    changed, no_list, mismatched = [], [], []  # reported once, at the end
    listed = False  # some store's answer had a cycle list

    def login_expired(acc_id, e):
        expired.add(acc_id)
        tally["failed"] += 1
        label = by_id[acc_id].get("label", acc_id)
        log.error("zomato dining_cycles (login %s): %s; skipping this login's stores", label, e)
        alerts.incident(f"Zomato session expired: {label}", str(e), "Run `python run.py zomato session` for this login, then run dining_cycles again.")

    log.info("zomato dining_cycles: checking %d stores, %s to %s", len(stores), start, end)
    for s in stores:
        acc_id = s["account_id"] if s["account_id"] in by_id else default
        res_id = str(s["res_id"])
        name = f"{s['brand']} · {s['outlet_name']} ({res_id})"
        if acc_id in expired:
            tally["skipped"] += 1
            continue
        try:
            try:
                cycles = fetch_cycles(creds[acc_id], res_id, start, end)
            except NoCycleList as e:
                worked[acc_id] = res_id
                no_list.append(f"{name}: {e}")
                continue
            worked[acc_id] = res_id
            listed = True
            for cycle in cycles:
                key = (res_id, cycle["payout_date"])
                if not force and cycle["status"] == "PAID" and key in done and done[key] == cycle["payout_amount"]:
                    continue
                try:
                    details = fetch_details(creds[acc_id], res_id, cycle)
                except FormatChanged as e:
                    tally["failed"] += 1
                    changed.append(f"{name} paid {cycle['payout_date']}: {e}")
                    log.error("zomato dining_cycles %s: not saved, %s", changed[-1].split(": ")[0], e)
                    continue
                details["breakdown"] = fetch_breakdown(creds[acc_id], res_id, cycle)
                settle(details, cycle, details["breakdown"])
                with db.transaction() as cur:
                    save(cur, res_id, s["outlet_id"], cycle, details, datetime.now(timezone.utc))
                tally["cycles"] += 1
                tally["orders"] += len(details["orders"])
                tally["lines"] += len(details["lines"])
                if not details["complete"]:
                    tally["mismatch"] += 1
                    # a transaction count that is off while the money matches is only logged
                    if details["difference"] is None or abs(details["difference"]) > TOLERANCE:
                        mismatched.append(f"{name} paid {cycle['payout_date']}: difference {details['difference']}")
                    log.warning("zomato dining_cycles %s %s: rows do not add up (%d of %d orders, difference %s)",
                                name, cycle["payout_date"], len(details["orders"]), cycle["order_count"], details["difference"])
                log.info("zomato dining_cycles %s paid %s: %d orders, %d ad / other lines", name, cycle["payout_date"], len(details["orders"]), len(details["lines"]))
        except NoAccess:
            tally["no_access"] += 1
            log.info("zomato dining_cycles %s: this login has no access", name)
        except PermissionError as e:
            # Zomato refuses an outlet this login does not own the same way as a dead login, so find out which it is
            if acc_id not in worked:
                unproven.setdefault(acc_id, (e, []))[1].append(name)
            elif _still_works(creds[acc_id], worked[acc_id], start, end):
                tally["no_access"] += 1
                log.warning("zomato dining_cycles %s: this login has no access", name)
            else:
                login_expired(acc_id, e)
        except FormatChanged as e:
            tally["failed"] += 1
            changed.append(f"{name}: {e}")
            log.error("zomato dining_cycles %s: not saved, %s", name, e)
        except RateLimited as e:
            tally["failed"] += 1
            log.error("zomato dining_cycles: %s; stopping this run, the next one continues", e)
            break
        except Exception as e:  # one store failing must not stop the rest
            tally["failed"] += 1
            log.error("zomato dining_cycles %s failed: %s: %s", name, type(e).__name__, str(e)[:300])
    for acc_id, (e, names) in unproven.items():
        if acc_id in worked:  # the login read another outlet, so these are simply not its outlets
            tally["no_access"] += len(names)
            log.warning("zomato dining_cycles: this login has no access to %s", "; ".join(names))
        elif acc_id not in expired:  # it read nothing at all: the login itself is refused
            login_expired(acc_id, e)
    if no_list and not listed:
        tally["failed"] += len(no_list)
        changed += no_list
        log.error("zomato dining_cycles: no store's answer had a cycle list: %s", no_list[0])
    elif no_list:
        log.info("zomato dining_cycles: no cycle list for %d stores", len(no_list))
    for title, items, action in (
            ("Zomato dining payout format changed", changed, "These were not saved. Update collector/zomato/dining_cycles.py to the new format, then run dining_cycles again."),
            ("Zomato dining payout does not add up", mismatched, "Compare these with Payouts on the Zomato partner site.")):
        if items:
            more = f" … and {len(items) - 8} more" if len(items) > 8 else ""
            alerts.incident(title, f"{len(items)}: " + "; ".join(items[:8]) + more, action)
    log.info("zomato dining_cycles: %d cycles saved (%d orders, %d ad / other lines), %d not adding up, %d stores without access, %d skipped, %d failed",
             tally["cycles"], tally["orders"], tally["lines"], tally["mismatch"], tally["no_access"], tally["skipped"], tally["failed"])
    return not tally["failed"]
