"""Zomato order history -> order_lines, for every Zomato id mapped to a store.

Asks Zomato's merchant dashboard for each store's order-history report (the same download the Order history page offers),
reads the zip + CSV straight from memory (nothing is written to disk) and keeps one row per item per order. Customer
columns (name, id, phone) are never read. Runs several times each morning: it re-reads the last ORDERS_DAYS days (default 2), and saving
is an upsert, so running twice is harmless. A run leaves out the stores that already have yesterday (see `pending`), so the
later runs of the day only ask for what Zomato had not published yet; --force or a backfill reads everything. The first run for an outlet can backfill: BACKFILL_FROM / BACKFILL_TO.

The report request carries the merchant user's id ("uuid"): set it per login in ORDER_USER_IDS=main:123456789,other:987654321.
"""

import csv
import io
import os
import random
import re
import time
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from core import alerts, config as cfg, db, logins, net, retry
from core.common import ConfigError, log, require_env
from core.refusals import Refusals

from .item_sales import _headers
from .outlets import _cookies

BASE = cfg.text("ZOMATO_ORDER_HISTORY_URL", "https://api.zomato.com/merchant-gw/web/order/history/download")
CSRF_URL = cfg.text("ZOMATO_CSRF_URL", "https://api.zomato.com/merchant-gw/set-csrf")
IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
DAYS = cfg.integer("ORDERS_DAYS", 2)
CHUNK_DAYS = cfg.integer("ORDERS_CHUNK_DAYS", 7)
BATCH = cfg.integer("ORDERS_BATCH", 10)  # outlets per report (Zomato takes a comma-separated list of ids)
POLL_TRIES = cfg.integer("ORDERS_POLL_TRIES", 30)
POLL_SEC = cfg.integer("ORDERS_POLL_SEC", 3)
REPORT_TYPE = cfg.text("ORDERS_DOWNLOAD_TYPE", "all_orders")  # set to "none" to leave it out, as an older script did
SKIP_LOGINS = {x.strip() for x in cfg.text("ORDERS_SKIP_LOGINS").split(",") if x.strip()}  # logins to leave out of this run, e.g. one whose id is being fixed
PACE_SEC = cfg.numbers("ORDERS_PACE_SEC", "2,4")  # pause between reports, so a long backfill stays under Zomato's limits
ITEM_SPLIT = re.compile(r",\s*(?=\d+\s*x\s)")
ITEM = re.compile(r"^\s*(\d+)\s*x\s*(.+?)\s*$", re.S)


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


def user_ids() -> dict[str, str]:
    """ORDER_USER_IDS=main:111,other:222 -> {'main': '111', 'other': '222'}"""
    out = {}
    for part in cfg.text("ORDER_USER_IDS").split(","):
        label, _, uid = part.partition(":")
        if label.strip() and uid.strip().isdigit():
            out[label.strip()] = uid.strip()
    return out


def parse_items(text: str) -> list[tuple[str, int]]:
    """'1 x Butter Chicken, 2 x Garlic Naan' -> [('Butter Chicken', 1), ('Garlic Naan', 2)], the same item twice added up."""
    merged: dict[str, int] = {}
    for chunk in ITEM_SPLIT.split(text or ""):
        m = ITEM.match(chunk)
        if m:
            name = re.sub(r"\s+", " ", m.group(2)).strip()[:255]
            merged[name] = merged.get(name, 0) + int(m.group(1))
    return list(merged.items())


def parse_time(text: str) -> datetime | None:
    """'09:15 PM, November 10 2026' (India time) -> an aware datetime."""
    try:
        return datetime.strptime((text or "").strip(), "%I:%M %p, %B %d %Y").replace(tzinfo=IST)
    except ValueError:
        return None


def money(text) -> Decimal | None:
    try:
        return Decimal(str(text or "").replace("₹", "").replace(",", "").strip())
    except InvalidOperation:
        return None


def parse_report(text: str, outlets: dict[str, int]) -> list[dict]:
    """The report CSV -> one dict per item per order, for the stores in `outlets` ({res_id: outlet id}). Customer columns are not read."""
    rows = []
    for r in csv.DictReader(io.StringIO(text)):
        outlet = outlets.get(str(r.get("Restaurant ID") or "").strip())
        order_id = str(r.get("Order ID") or "").strip()
        placed = parse_time(r.get("Order Placed At"))
        items = parse_items(r.get("Items in order"))
        if outlet is None or not order_id or placed is None or not items:
            continue
        local = placed.astimezone(IST).replace(tzinfo=None)
        subtotal, total = money(r.get("Bill subtotal")), money(r.get("Total"))
        for name, qty in items:
            rows.append({"outlet": outlet, "order_id": order_id, "placed_at": placed, "order_date": cfg.business_date(local),
                         "mealtime": cfg.mealtime(local.hour), "status": (r.get("Order Status") or "").strip()[:40],
                         "reason": (r.get("Cancellation / Rejection reason") or "").strip()[:255], "item": name, "qty": qty,
                         "unit_price": (subtotal / qty).quantize(Decimal("0.01")) if subtotal is not None and len(items) == 1 and qty else None,
                         "subtotal": subtotal, "total": total})
    return rows


_TOKENS: dict[str, str] = {}  # the saved login's csrf cookie -> the fresh token Zomato gave for it this run


def _fresh_token(cookies: dict, headers: dict) -> str | None:
    """Zomato's gateway hands out a new CSRF token on request (the review replies job does the same). None when it will not."""
    import requests

    try:
        r = requests.post(CSRF_URL, headers=headers, cookies=cookies, json={}, timeout=10)
        return r.json().get("csrf") if r.ok else None
    except Exception:  # noqa: BLE001  the saved token may still work
        return None


def _use_token(headers: dict, token: str) -> None:
    headers["x-zomato-csrft"] = headers["x-zomato-mx-csrf-token"] = token


def _download(cookies: dict, user_id: str, res_id: str, start: date, end: date) -> str:
    """Ask for the report, wait for it, read it into memory. Nothing is saved to disk."""
    import requests

    headers = _headers(cookies)
    key = cookies.get("csrf", "")
    if _TOKENS.get(key):
        _use_token(headers, _TOKENS[key])
    body = {"uuid": user_id, "start_date": start.isoformat(), "end_date": end.isoformat(), "res_id": str(res_id)}
    if REPORT_TYPE and REPORT_TYPE != "none":
        body["download_type"] = REPORT_TYPE
    resp = net.post(f"{BASE}/query", "zomato orders", headers=headers, cookies=cookies, json=body)
    if resp.status_code == 419:  # the gateway says the saved CSRF token no longer matches: ask for a fresh one and try once more
        token = _fresh_token(cookies, headers)
        if token:
            _TOKENS[key] = token
            _use_token(headers, token)
            resp = net.post(f"{BASE}/query", "zomato orders", headers=headers, cookies=cookies, json=body)
    if resp.status_code == 419:
        raise PermissionError("Zomato rejected the saved login token (419, CSRF mismatch) and would not give a new one: log in again on the Sessions page")
    if resp.status_code in (401, 403):
        raise PermissionError(f"Zomato refused the order history request ({resp.status_code}): check the login and ORDER_USER_IDS")
    if resp.status_code >= 400:
        raise RuntimeError(f"Zomato answered {resp.status_code} to the order report request: {resp.text[:200]!r}")
    answer = resp.json()
    link = answer.get("download_link")
    for _ in range(POLL_TRIES):
        if link:
            break
        if answer.get("download_status") in ("failed", "error"):
            raise RuntimeError("Zomato could not build the order report")
        time.sleep(POLL_SEC)
        resp = net.get(f"{BASE}/status", "zomato orders", headers=headers, cookies=cookies,
                       params={"uuid": user_id, "query_id": answer.get("query_id", ""), **({"download_type": REPORT_TYPE} if REPORT_TYPE and REPORT_TYPE != "none" else {})})
        if resp.status_code in (401, 403, 419):
            raise PermissionError(f"Zomato refused the order history status check ({resp.status_code})")
        if resp.status_code >= 400:
            raise RuntimeError(f"Zomato answered {resp.status_code} to the order report status check: {resp.text[:200]!r}")
        answer = {**answer, **resp.json()}
        link = answer.get("download_link")
    if not link:
        seen = {k: v for k, v in answer.items() if k not in ("download_link", "uuid") and isinstance(v, (str, int, float, bool, type(None)))}
        raise RuntimeError(f"Zomato's order report was not ready in time (Zomato's last answer: {str(seen)[:300]})")  # what it said, never a link
    content = requests.get(link, timeout=cfg.integer("PAYOUT_DOWNLOAD_TIMEOUT_SEC", 120)).content  # signed link: no cookies
    if content[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(content))
        content = z.read(z.namelist()[0])
    return content.decode("utf-8-sig", errors="replace")


SAVE = """INSERT INTO order_lines (outlet_id, platform, order_id, placed_at, order_date, mealtime, status, rejection_reason, item_name,
                                 quantity, unit_price, order_subtotal, order_total, created_at)
         VALUES (%(outlet)s, 'zomato', %(order_id)s, %(placed_at)s, %(order_date)s, %(mealtime)s, %(status)s, %(reason)s, %(item)s,
                 %(qty)s, %(unit_price)s, %(subtotal)s, %(total)s, now())
         ON CONFLICT (platform, order_id, item_name) DO UPDATE SET status = EXCLUDED.status, rejection_reason = EXCLUDED.rejection_reason,
             quantity = EXCLUDED.quantity, unit_price = EXCLUDED.unit_price, order_subtotal = EXCLUDED.order_subtotal,
             order_total = EXCLUDED.order_total"""


def save(rows: list[dict]) -> int:
    if rows:
        with db.transaction() as cur:
            cur.executemany(SAVE, rows)
    return len(rows)


def windows(start: date, end: date) -> list[tuple[date, date]]:
    out, cur = [], start
    while cur <= end:
        stop = min(cur + timedelta(days=CHUNK_DAYS - 1), end)
        out.append((cur, stop))
        cur = stop + timedelta(days=1)
    return out


def pending(stores: list, have: set) -> list:
    """The stores whose yesterday is not in yet. `have`: outlet ids already holding yesterday's orders, read after that day ended."""
    return [s for s in stores if s["outlet_id"] not in have]


def yesterday_cutoff(now: datetime) -> tuple[date, datetime]:
    """(yesterday's service day, the moment it ended). A store counts as having yesterday only when some of its orders for that day
    were saved after it ended: an order read during the day itself says nothing about the evening and the late night."""
    today = cfg.business_date(now)
    ended = datetime.combine(today, datetime.min.time(), tzinfo=IST) + timedelta(hours=cfg.mapping("meal_windows")["windows"][0]["from"])
    return today - timedelta(days=1), ended


def outlets_with_yesterday(cur, now: datetime) -> set:
    day, ended = yesterday_cutoff(now)
    cur.execute("SELECT DISTINCT outlet_id FROM order_lines WHERE platform = 'zomato' AND order_date = %s AND created_at >= %s", (day, ended))
    return {r["outlet_id"] for r in cur.fetchall()}


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("zomato orders: %s", e)
        return False
    with db.transaction() as cur:
        accs = {a: db.get_account(cur, "zomato", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, z.account_id, b.name AS brand, bo.outlet_name
                       FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id
                       JOIN brands b ON b.id = bo.brand_id
                       WHERE bo.is_active AND z.is_active ORDER BY bo.id""")
        stores = logins.keep_mine(cur, "zomato", accs.values(), cfg.keep_stores(cur.fetchall()), "zomato orders")
    if not stores:
        log.info("zomato orders: no Zomato ids are mapped to stores yet")
        return True
    # The job runs again through the morning until Zomato has published yesterday: stores that already have it are left alone.
    if not (force or os.getenv("ONLY_RES_IDS") or os.getenv("BACKFILL_FROM") or os.getenv("BACKFILL_TO")):
        with db.transaction() as cur:
            have = outlets_with_yesterday(cur, datetime.now(IST))
        total, stores = len(stores), pending(stores, have)
        log.info("zomato orders: %s of %s store(s) still need yesterday", len(stores), total)
        if not stores:
            return True
    by_id = {a["id"]: a for a in accs.values()}
    creds = {a["id"]: _cookies(db.load_credentials(a)) for a in accs.values()}
    default = next(iter(by_id))
    uids = user_ids()
    today = datetime.now(IST).date()
    start, end = cfg.date_range(today - timedelta(days=DAYS - 1), today)
    spans = windows(start, end)
    ok, skipped, saved_total, failures = True, set(), 0, []
    refusals = Refusals("zomato orders")  # a refused store is skipped and counted; a login is expired only when none of its stores answered
    by_login: dict[int, list] = {}
    for s in stores:
        acc_id = s["account_id"] if s["account_id"] in by_id else default
        label = by_id[acc_id]["label"]
        if label in SKIP_LOGINS:  # left out on purpose: not an error, and no waiting on its reports
            if label not in skipped:
                skipped.add(label)
                log.info("zomato orders: login '%s' is left out of this run (ORDERS_SKIP_LOGINS)", label)
            continue
        if label not in uids:
            if label not in skipped:
                skipped.add(label)
                log.warning("zomato orders: no user id for login '%s' (set ORDER_USER_IDS=%s:<id>); its stores are skipped", label, label)
            ok = False
            continue
        by_login.setdefault(acc_id, []).append(s)

    def fetch(acc_id: int, group: list) -> int:
        """One report per date window for these stores; saved as it arrives. Returns the order lines saved."""
        label, n = by_id[acc_id]["label"], 0
        outlets = {str(s["res_id"]): s["outlet_id"] for s in group}
        for a, b in spans:
            text = retry.call(lambda: _download(creds[acc_id], uids[label], ",".join(outlets), a, b),
                              f"zomato orders {len(group)} stores", quiet=True)
            n += save(parse_report(text, outlets))
        return n

    worked: set = set()

    def one_by_one(acc_id: int, group: list, why: str) -> int:
        nonlocal ok
        saved = 0
        log.warning("zomato orders: a batch of %s stores failed (%s); trying them one by one", len(group), why)
        for s in group:
            if refusals.is_dead(acc_id):
                break
            try:
                saved += fetch(acc_id, [s])
                worked.add(acc_id)
                refusals.success(acc_id)
            except PermissionError as pe:
                ok = False
                failures.append(f"PermissionError: {str(pe)[:160]}")
                refusals.refused(acc_id, f"{s['brand']} · {s['outlet_name']} ({s['res_id']})", pe)
            except Exception as se:  # noqa: BLE001
                ok = False
                failures.append(f"{type(se).__name__}: {str(se)[:160]}")
                log.warning("zomato orders %s · %s (%s) failed: %s: %s", s["brand"], s["outlet_name"], s["res_id"], type(se).__name__, str(se)[:220])
        return saved

    first = True
    for acc_id, mine in by_login.items():
        label = by_id[acc_id]["label"]
        for i in range(0, len(mine), max(1, BATCH)):
            group = mine[i:i + max(1, BATCH)]
            if refusals.is_dead(acc_id):
                break
            if not first:
                time.sleep(random.uniform(*PACE_SEC))
            first = False
            try:
                saved = fetch(acc_id, group)
                worked.add(acc_id)
                refusals.success(acc_id)
            except PermissionError as e:
                # a refusal is judged store by store: the stores this login cannot open are skipped, the rest still run
                saved = one_by_one(acc_id, group, f"refused ({e})")
            except Exception as e:  # noqa: BLE001
                # one bad store must not hold up the rest of its batch: try the stores one at a time
                saved = one_by_one(acc_id, group, f"{type(e).__name__}: {str(e)[:220]}")
            saved_total += saved
            log.info("zomato orders (%s): %s stores, %s order lines, %s to %s", label, len(group), saved, start, end)
    refusals.summary()  # a login that was refused and never answered is flagged expired here, after every store has had its turn
    if len(failures) >= max(3, len(stores) // 5):
        alerts.incident("Zomato order history failing", f"{len(failures)} of {len(stores)} stores failed. Example: {failures[0]}",
                        "Check the collector window and the Zomato login. Order history for those stores is not up to date.")
    log.info("zomato orders: %s order lines saved across %s stores (%s to %s)", saved_total, len(stores), start, end)
    return ok
