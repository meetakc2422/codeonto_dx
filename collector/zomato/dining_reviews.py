"""Dine-in reviews from the District app -> reviews, for mapped Zomato outlets that none of our Zomato logins can see.

District (Zomato's dining app) shows any restaurant's dine-in reviews to a diner: `review/listing`, 20 at a time. It is the same
review as on Zomato, with the same review id, so it is saved as a Zomato review and can never be stored twice. Outlets that do have
a login are left to run.py zomato reviews, which already brings their dine-in reviews; saving them here first would make that job
think it had caught up and stop before older delivery reviews.

Reviews are read newest first until one we already have. An outlet's first run goes back to the start of this month. District gives
only an age ("3 weeks ago"), so reviewed_at is an estimate: close for recent reviews, up to a month out for "1 month ago". The run just after midnight matters most: every review of the day before still reads "N hours ago",
so it lands on the right day for the daily dining report. Long reviews are cut short in this list and saved ending in "…".

Uses the District customer login of the dining offers job (Sessions page, District app).
Run:  python run.py zomato dining_reviews     (--res-id 123 for some outlets, --start 2026-10-01 to go further back)
"""

import json
import os
import re
from datetime import datetime, timedelta, timezone

from core import alerts, config as cfg, db
from core.common import ConfigError, log, require_env

from .dining import _post, _session
from .reviews import parse_date

IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
PAGE = 20
MAX_PAGES = cfg.integer("DINING_REVIEW_PAGES", 50)
FIRST_LOAD, LOAD_MORE, SORTED = 1, 2, 3  # what the app says it is doing; an offset only counts with LOAD_MORE
REVIEW_ID = re.compile(rb"review_id=(\d+)")
CUT = re.compile(r"\s*\.{3}<[^<>]*Read more\}>$")  # the list shows only the first ~160 characters of a long review or reply


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


# ---- protobuf: the app publishes no schema, so fields are read by number ------------------------------------------

def _varint(b: bytes, i: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        n |= (b[i] & 0x7F) << shift
        shift += 7
        i += 1
        if not b[i - 1] & 0x80:
            return n, i


def fields(b: bytes) -> list[tuple[int, object]]:
    """[(field number, value)] of one message: int for numbers, bytes for text and nested messages."""
    out, i = [], 0
    while i < len(b):
        key, i = _varint(b, i)
        kind = key & 7
        if kind == 0:
            value, i = _varint(b, i)
        elif kind in (1, 5):
            size = 8 if kind == 1 else 4
            value, i = b[i:i + size], i + size
        elif kind == 2:
            size, i = _varint(b, i)
            if i + size > len(b):
                raise ValueError("cut short")
            value, i = b[i:i + size], i + size
        else:
            raise ValueError(f"unknown wire type {kind}")
        out.append((key >> 3, value))
    return out


def dig(b: bytes, *path: int):
    """The first value at a path of field numbers, or None."""
    for n in path:
        if not isinstance(b, bytes):
            return None
        b = next((v for f, v in fields(b) if f == n), None)
    return b


def text(b: bytes, *path: int) -> str:
    v = dig(b, *path)
    return CUT.sub("…", v.decode("utf-8", "replace").strip()) if isinstance(v, bytes) else ""


def _number(n: int) -> bytes:
    out = b""
    while n > 0x7F:
        out += bytes([n & 0x7F | 0x80])
        n >>= 7
    return out + bytes([n])


def _field(n: int, value: bytes) -> bytes:
    return _number(n << 3 | 2) + _number(len(value)) + value


def request_body(res_id: str, offset: str = "") -> bytes:
    pair = lambda k, v: _field(3, _field(1, k.encode()) + _field(2, v.encode()))
    return ((_field(2, offset.encode()) if offset else b"") + pair("page_type", "reviews") + pair("res_id", res_id)
            + bytes([4 << 3, LOAD_MORE if offset else SORTED]) + _field(5, b"Relevance") + _field(5, b"Latest"))


# ---- reading a page -----------------------------------------------------------------------------------------------

def age_to_date(age: str, now: datetime) -> datetime:
    m = re.search(r"(\d+)\s+years?\s+ago", age)
    return now - timedelta(days=365 * int(m.group(1))) if m else parse_date(age)


def parse_page(raw: bytes, now: datetime | None = None) -> tuple[list[dict], str]:
    """(reviews, offset of the next page or "" on the last one). The page is a list of blocks; a review is its header block
    (field 42: who, when, stars) and the blocks up to the next header: its text (3) and the restaurant's reply (49)."""
    now = now or datetime.now(IST)
    page = fields(raw)
    out, cur = [], None
    for n, block in page:
        if n != 2 or not isinstance(block, bytes):
            continue
        head = dig(block, 42, 1, 2)
        if head:
            when, _, badge = text(head, 2, 1).partition("|")
            stars = text(head, 7, 1, 1)
            cur = {"ext": "", "author": text(head, 1, 1)[:255], "rating": float(stars) if re.fullmatch(r"\d(\.\d)?", stars) else None,
                   "age": when.strip(), "verified": "verified" in badge.lower(), "body": "", "reply": "", "reply_age": ""}
            out.append(cur)
        if cur is None:
            continue
        found = REVIEW_ID.search(block)
        if found and not cur["ext"]:
            cur["ext"] = found.group(1).decode()
        cur["body"] = cur["body"] or text(block, 3, 1, 1, 1)
        reply = dig(block, 49, 1, 2)
        if reply:
            cur["reply"], cur["reply_age"] = text(reply, 5, 1, 1), text(reply, 3, 1)
    for r in out:
        r["at"] = age_to_date(r["age"], now)
    more = dict((n, v) for n, v in page if n in (4, 5))
    offset = more.get(4, b"")
    return [r for r in out if r["ext"]], offset.decode() if more.get(5) and isinstance(offset, bytes) else ""


def fetch_page(headers: dict, res_id: str, offset: str) -> bytes:
    drop = {"content-length", "host", "accept", "content-type", "accept-encoding"}
    h = {k: v for k, v in headers.items() if k.lower() not in drop}
    h.update({"accept": "application/x-protobuf", "content-type": "application/x-protobuf", "accept-encoding": "gzip"})
    return _post(h, "review/listing", data=request_body(res_id, offset)).content


def collect(get, known, since: datetime, all_since: bool = False) -> list[dict]:
    """Reviews newest first until one we already have, one older than `since` when we have none yet, or the last page.
    get(offset) -> page bytes; known(ids) -> those already saved. all_since: a backfill, so go to `since` whatever is saved."""
    out, seen, offset = [], set(), ""
    for _ in range(MAX_PAGES):
        rows, following = parse_page(get(offset))
        rows = [r for r in rows if r["ext"] not in seen]
        if not rows:
            break
        seen |= {r["ext"] for r in rows}
        have = known([r["ext"] for r in rows])
        out += [{**r, "known": r["ext"] in have} for r in rows if r["at"] >= since or r["ext"] in have]
        if (have and not all_since) or rows[-1]["at"] < since or not following:
            break
        offset = following
    else:
        log.warning("zomato dining_reviews: stopped after %s pages (DINING_REVIEW_PAGES)", MAX_PAGES)
    return out


# ---- saving -------------------------------------------------------------------------------------------------------

def save(cur, outlet_id: int, rows: list[dict]) -> tuple[int, int]:
    """(new reviews, restaurant replies saved). A review we have only gains its reply; nothing else on it is touched."""
    new = replies = 0
    for r in rows:
        if not r["known"]:
            raw = {"source": "district", "verified_visit": r["verified"], "review_info": {"rating": r["rating"], "display_date": r["age"]}}
            cur.execute("""INSERT INTO reviews (outlet_id, platform, external_review_id, author_name, rating, title, body, sentiment,
                                                reviewed_at, reply_status, raw, created_at, updated_at)
                           VALUES (%s, 'zomato', %s, %s, %s, '', %s, %s, %s, 'pending', %s::jsonb, now(), now())
                           ON CONFLICT (platform, external_review_id) DO NOTHING""",
                        (outlet_id, r["ext"], r["author"], r["rating"], r["body"], cfg.sentiment(r["rating"]), r["at"], json.dumps(raw)))
            new += cur.rowcount
        if r["reply"]:
            cur.execute("""UPDATE reviews SET reply_status = 'replied', updated_at = now()
                           WHERE platform = 'zomato' AND external_review_id = %s AND reply_status <> 'replied' RETURNING id""", (r["ext"],))
            changed = cur.fetchone()
            if changed:
                at = age_to_date(r["reply_age"], datetime.now(IST))
                cur.execute("""INSERT INTO review_replies (review_id, body, source, status, error, published_at, created_at)
                               VALUES (%s, %s, 'platform', 'published', '', %s, now())""", (changed["id"], r["reply"], at))
                replies += 1
    return new, replies


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
        headers = _session()
    except ConfigError as e:
        log.error("zomato dining_reviews: %s", e)
        return False
    with db.transaction() as cur:
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, b.name AS brand, bo.outlet_name
                       FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                       WHERE bo.is_active AND z.is_active AND z.account_id IS NULL ORDER BY bo.id""")
        stores = cfg.keep_stores(cur.fetchall())
    if not stores:
        log.info("zomato dining_reviews: no mapped outlets without a Zomato login")
        return True
    today = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0)
    back = os.getenv("BACKFILL_FROM", "")
    # at least a week, so early in a month an outlet still on its first run does not lose the last days of the month before
    since = datetime.fromisoformat(back).replace(tzinfo=IST) if back else min(today.replace(day=1), today - timedelta(days=7))

    def known(ids: list[str]) -> set[str]:
        with db.transaction() as cur:
            cur.execute("SELECT external_review_id FROM reviews WHERE platform = 'zomato' AND external_review_id = ANY(%s)", (ids,))
            return {r["external_review_id"] for r in cur.fetchall()}

    ok, total = True, 0
    for s in stores:
        rid = str(s["res_id"])
        try:
            rows = collect(lambda offset: fetch_page(headers, rid, offset), known, since, bool(back))
            with db.transaction() as cur:  # all of an outlet's pages at once: a half-saved run would look caught up to the next one
                new, replies = save(cur, s["outlet_id"], rows)
            total += new
            log.info("zomato dining_reviews %s · %s (%s): %s new, %s replies", s["brand"], s["outlet_name"], rid, new, replies)
        except PermissionError as e:
            log.error("zomato dining_reviews: %s", e)
            alerts.incident("District app login refused", str(e), "Paste a fresh District app request on the dashboard's Sessions page.")
            return False
        except Exception as e:  # noqa: BLE001  one outlet must not stop the rest
            log.exception("zomato dining_reviews %s failed: %s", rid, e)
            ok = False
    log.info("zomato dining_reviews: %s new across %s outlets", total, len(stores))
    return ok
