"""Rejected and timed-out Zomato orders, read from the merchant dashboard's order history, for the "Rejected / timed-out orders" alert.

One call to `order/history/get-all-v2` lists today's orders in those two states for as many outlets as it is given (res ids joined by
commas), 10 a time, newest first. Each entry has the order id, status, time, items, amount and the reason, but not which outlet it
belongs to; so a login's outlets are asked a few at a time, and only when an order we have not seen turns up are those few asked one
by one to find whose it is. Asked for too many outlets, Zomato lists nothing and says so only with "orderHistoryUnavailableConfig":
that is a refusal, never "no orders", and the group is asked again in halves. Only outlets of clients that have a recipient with the alert switched on (Alerts settings) are asked at all.

New orders go into rejected_orders; core.notify then sends the alert (WhatsApp / email) to the people who ticked it.
"""

import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from core import alerts, config as cfg, db, logins, notify, retry
from core.common import ConfigError, log, require_env

from .offline_hours import RateLimited
from .outlets import _cookies
from .reviews import _headers

IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
URL = cfg.text("ZOMATO_ORDER_LIST_URL", "https://api.zomato.com/merchant-gw/web/order/history/get-all-v2")
STATES = "TIMEOUT,REJECTED"
PAGE_LIMIT = 10
MAX_PAGES = cfg.integer("REJECTED_ORDERS_MAX_PAGES", 20)
BATCH = cfg.integer("REJECTED_ORDERS_BATCH", 10)  # on 23 Dec 2026 Zomato refused 10 at once and answered 5; a refused group is halved
STYLED = re.compile(r"\{[a-z]+-\d+\|(.*)\}>?\s*$", re.S)
TIME = re.compile(r"(\d{1,2}:\d{2}\s*[AP]M)\s*\|\s*(\d{1,2})\s+([A-Za-z]+)")


class Unavailable(Exception):
    """Zomato did not show the order history for this many outlets."""


def pause() -> None:
    time.sleep(__import__("random").uniform(*cfg.numbers("REJECTED_ORDERS_PACE_SEC", "0.5,1.5")))


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


def plain(text) -> str:
    """'<regular-200|{grey-700|By Anirudh Singh}>' -> 'By Anirudh Singh' (the dashboard sends styled text)."""
    text = (text.get("text") if isinstance(text, dict) else text) or ""
    m = STYLED.search(text)
    return (m.group(1) if m else text).strip()


def parse_time(text: str, today) -> datetime | None:
    """'10:56 AM | 22 December' -> that moment in IST, in the year of today (or the one before, around New Year)."""
    m = TIME.search(text or "")
    if not m:
        return None
    try:
        at = datetime.strptime(f"{m.group(1).upper().replace(' ', '')} {m.group(2)} {m.group(3)[:3].title()} {today.year}", "%I:%M%p %d %b %Y").replace(tzinfo=IST)
    except ValueError:
        return None
    return at.replace(year=today.year - 1) if at.date() > today + timedelta(days=1) else at


def parse_order(snippet: dict, today) -> dict | None:
    """One entry of the list -> {order_id, state, placed_at, items, amount, reason}, or None when it isn't readable."""
    info = snippet.get("infoList") or []
    status = plain(((snippet.get("primaryTag") or {}).get("label"))).upper()
    placed = parse_time(plain(snippet.get("topRightText")), today)
    if not snippet.get("id") or not status or not placed:
        return None
    items = plain((info[1].get("leftText") if len(info) > 1 else None)) if len(info) > 1 else ""
    amount = None
    if len(info) > 1:
        try:
            amount = Decimal(re.sub(r"[^\d.]", "", plain(info[1].get("rightText"))) or "x")
        except InvalidOperation:
            amount = None
    reason = plain(info[2].get("leftText")) if len(info) > 2 else ""
    return {"order_id": str(snippet["id"]), "state": "timeout" if "TIME" in status else "rejected", "placed_at": placed,
            "items": items[:300], "amount": amount, "reason": reason[:200]}


def _fetch_page(cookies: dict, res_ids: list[str], day, postback: str) -> dict:
    import requests

    body = {"res_Id": ",".join(res_ids), "limit": PAGE_LIMIT, "order_type": "", "created_at": f"{day},{day + timedelta(days=1)}",
            "postback_params": postback, "state": STATES, "rating": "", "get_filters": False}
    resp = requests.post(URL, json=body, headers={**_headers(cookies), "content-type": "application/json", "user-agent": cfg.user_agent()},
                         cookies=cookies, timeout=cfg.http_timeout())
    if resp.status_code in (401, 403):
        raise PermissionError("Zomato session expired; run `run.py zomato session` for this account")
    if resp.status_code == 429:
        raise RateLimited("Zomato rate limit (429) on the order history")
    resp.raise_for_status()
    return resp.json()


def fetch_orders(cookies: dict, res_ids: list[str], day, today=None) -> list[dict]:
    """Every rejected / timed-out order of these outlets on that day, across pages."""
    out, postback = [], ""
    for _ in range(MAX_PAGES):
        data = retry.call(lambda: _fetch_page(cookies, res_ids, day, postback), "zomato rejected_orders", slow=(RateLimited,))
        listed = data.get("snippets") or []
        if not listed and data.get("orderHistoryUnavailableConfig"):
            raise Unavailable(f"order history not shown for {len(res_ids)} outlet(s)")
        read = [o for o in (parse_order(s, today or day) for s in listed) if o]
        if len(read) < len(listed):
            log.error("zomato rejected_orders: %s of %s listed orders could not be read; Zomato may have changed the page", len(listed) - len(read), len(listed))
        out += read
        postback = data.get("postbackParams") or ""
        if not data.get("hasMore"):
            break
        pause()
    return out


def fetch_group(cookies: dict, res_ids: list[str], day) -> list[tuple[list[dict], list[str]]]:
    """[(orders, the outlets they are from)] for a group of outlets, halving the group while Zomato refuses it."""
    try:
        return [(fetch_orders(cookies, res_ids, day), res_ids)]
    except Unavailable as e:
        pause()
        if len(res_ids) == 1:
            log.error("zomato rejected_orders: %s: %s, so its rejected orders are not known", res_ids[0], e)
            return []
        half = len(res_ids) // 2
        return fetch_group(cookies, res_ids[:half], day) + fetch_group(cookies, res_ids[half:], day)


def find_outlets(cookies: dict, res_ids: list[str], day, wanted: set[str]) -> dict[str, str]:
    """{order_id: res_id}: which outlet each wanted order belongs to, asking one outlet at a time until all are found."""
    found = {}
    for rid in res_ids:
        if not wanted - set(found):
            break
        for o in fetch_orders(cookies, [rid], day):
            if o["order_id"] in wanted:
                found[o["order_id"]] = rid
        pause()
    return found


def save(cur, rows: list[dict]) -> int:
    n = 0
    for r in rows:
        cur.execute("""INSERT INTO rejected_orders (outlet_id, platform, order_id, state, placed_at, items, amount, reason, seen_at)
                       VALUES (%s, 'zomato', %s, %s, %s, %s, %s, %s, now()) ON CONFLICT (platform, order_id) DO NOTHING""",
                    (r["outlet_id"], r["order_id"], r["state"], r["placed_at"], r["items"], r["amount"], r["reason"]))
        n += cur.rowcount
    return n


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("zomato rejected_orders: %s", e)
        return False
    with db.transaction() as cur:
        accs = {a: db.get_account(cur, "zomato", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, z.account_id
                       FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                       WHERE bo.is_active AND z.is_active
                         AND EXISTS (SELECT 1 FROM alert_recipients r WHERE r.client_id = b.client_id AND r.is_active AND r.rejection_alerts)
                       ORDER BY bo.id""")
        stores = logins.keep_mine(cur, "zomato", accs.values(), cur.fetchall(), "zomato rejected_orders")
    if not stores:
        log.info("zomato rejected_orders: no client has this alert switched on")
        return True
    by_id = {a["id"]: a for a in accs.values()}
    default = next(iter(by_id))
    by_login: dict[int, dict[str, int]] = {}
    for s in stores:
        by_login.setdefault(s["account_id"] if s["account_id"] in by_id else default, {})[str(s["res_id"])] = s["outlet_id"]
    day = datetime.now(IST).date()
    ok, saved = True, 0
    for acc_id, outlets in by_login.items():
        name = by_id[acc_id]["label"]
        try:
            cookies = _cookies(db.load_credentials(by_id[acc_id]))
            ids = list(outlets)
            groups = []
            for i in range(0, len(ids), BATCH):
                if i:
                    pause()
                groups += fetch_group(cookies, ids[i:i + BATCH], day)
            orders = [o for got, _ in groups for o in got]
            with db.transaction() as cur:
                cur.execute("SELECT order_id FROM rejected_orders WHERE platform = 'zomato' AND order_id = ANY(%s)", ([o["order_id"] for o in orders],))
                have = {r["order_id"] for r in cur.fetchall()}
            new = [o for o in orders if o["order_id"] not in have]
            if not new:
                log.info("zomato rejected_orders %s: %s outlets asked, %s order(s) listed today, none new", name, len(ids), len(orders))
                continue
            owner = {}
            for got, group in groups:
                wanted = {o["order_id"] for o in got} - have
                if wanted:
                    owner |= {oid: group[0] for oid in wanted} if len(group) == 1 else find_outlets(cookies, group, day, wanted)
            rows = [{**o, "outlet_id": outlets[owner[o["order_id"]]]} for o in new if o["order_id"] in owner]
            if len(rows) < len(new):
                log.warning("zomato rejected_orders %s: %s order(s) could not be matched to an outlet; trying again next run", name, len(new) - len(rows))
            with db.transaction() as cur:
                saved += save(cur, rows)
            log.info("zomato rejected_orders %s: %s new of %s listed", name, len(rows), len(orders))
        except PermissionError as e:
            log.error("zomato rejected_orders %s: %s", name, e)
            db.mark_session_expired(by_id[acc_id]["id"], f"zomato rejected_orders: {e}")
            alerts.incident(f"Zomato session expired: {name}", str(e), f"Use Log in again on the Sessions page, or run `python run.py zomato session --account {name}`.")
            ok = False
        except Exception as e:  # noqa: BLE001
            log.exception("zomato rejected_orders %s failed: %s", name, e)
            ok = False
    if saved:
        notify.send(("rejected",))  # WhatsApp / email to the people who ticked it (Alerts settings)
    return ok


def explain(brand: str) -> None:
    """`python -m zomato.rejected_orders "brand name"`: what Zomato's order history answers for a brand's outlets today, asked all
    together, a few at a time and one by one. Only reads: nothing is saved or sent, and no customer details are shown."""
    day = datetime.now(IST).date()
    with db.transaction() as cur:
        cur.execute("""SELECT bo.zomato_res_id AS res_id, z.area, a.label AS login FROM brand_outlets bo
                       JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                       JOIN platform_accounts a ON a.id = z.account_id
                       WHERE bo.is_active AND z.is_active AND b.name ILIKE %s ORDER BY a.label, z.area""", (f"%{brand}%",))
        stores = cur.fetchall()
    if not stores:
        print(f"No outlet of a brand like '{brand}' is on one of our Zomato logins")
        return

    def ask(cookies, ids, states):
        """'listed, readable, statuses' of the first page (10 orders at most)."""
        global STATES
        kept, STATES = STATES, states
        try:
            data = _fetch_page(cookies, ids, day, "")
        except Exception as e:  # noqa: BLE001  shown, so the other questions still get asked
            return f"{type(e).__name__}: {str(e)[:120]}"
        finally:
            STATES = kept
            time.sleep(0.7)
        got = data.get("snippets") or []
        tags = [plain((x.get("primaryTag") or {}).get("label")) for x in got]
        said = "" if got else f" | answer has: {', '.join(sorted(data))[:120]} {str(data.get('message') or data.get('status') or '')[:80]}"
        return f"{len(got)} listed, {sum(bool(parse_order(x, day)) for x in got)} readable{', more' if data.get('hasMore') else ''} {dict((t, tags.count(t)) for t in tags) or ''}{said}"

    for login in dict.fromkeys(s["login"] for s in stores):
        with db.transaction() as cur:
            cookies = _cookies(db.load_credentials(db.get_account(cur, "zomato", login)))
        mine = [s for s in stores if s["login"] == login]
        ids = [str(s["res_id"]) for s in mine]
        print(f"LOGIN {login}, {day}: {len(ids)} outlets")
        for n in sorted({len(ids), min(10, len(ids)), min(5, len(ids)), min(3, len(ids))}, reverse=True):
            print(f"  first {n} together | rejected: {ask(cookies, ids[:n], STATES)} | any status: {ask(cookies, ids[:n], '')}")
        for s in mine:
            print(f"  {s['area']} ({s['res_id']}) | rejected: {ask(cookies, [str(s['res_id'])], STATES)} | any status: {ask(cookies, [str(s['res_id'])], '')}")


if __name__ == "__main__":
    import sys

    if not sys.argv[1:]:
        sys.exit('Which brand? e.g. python -m zomato.rejected_orders "cake o clock"')
    explain(" ".join(sys.argv[1:]))
