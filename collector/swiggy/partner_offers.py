"""Swiggy partner dashboard discounts -> partner_offers, for the Swiggy ids mapped to the restaurants chosen on the site's Menu & Discounts page (every mapped one while none is chosen).

These are the discounts each outlet has SET UP on the partner dashboard (its ssdSubscriptionDetails query, status ACTIVE). The offers
job (core/offers.py) compares them with what the customer app shows and mails ops when one that should be on is not showing.

Runs daily from Task Scheduler but reads everything only on the 1st, 11th and 21st of the month (PARTNER_OFFERS_DAYS=1,11,21), or when the
last read is older than 11 days (a missed day while the server was off). On any other day it reads just the outlets it has never read, so a newly
mapped outlet gets its discounts at the next daily run with nobody uploading anything. `--force` reads everything now.
Dry run (asks a few outlets, prints what came back, saves nothing):  `python run.py swiggy partner_offers --dry-run`

Not yet checked against a real Swiggy reply: the date format, the day-of-week values and the user segment names. Anything this cannot
read with certainty is saved as unknown and never alerted on (see core/offers.partner_missing).
"""

import json
import os
from datetime import date, datetime, timedelta, timezone

from core import config as cfg, db, net
from core.common import ConfigError, log

from swiggy.business import ORIGIN, config  # noqa: F401  (config: used by run.py --check)

URL = cfg.text("SWIGGY_PARTNER_OFFERS_URL", "https://vhc-composer.swiggy.com/query?query=ssdSubscriptionDetails")
IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
BATCH = cfg.integer("SWIGGY_PARTNER_OFFERS_BATCH", 50)
DAYS = {int(d) for d in (os.getenv("PARTNER_OFFERS_DAYS") or "1,11,21").split(",") if d.strip().isdigit()}
STALE_DAYS = 11
DRY_OUTLETS = cfg.integer("SWIGGY_T1_DRY_OUTLETS", 3)

QUERY = """query{ ssdSubscriptionDetails(restaurantIds:[%s] status:["ACTIVE"]) { ssdSubscriptionDetails{
  startDate endDate tag restaurantIds userSegment vendorTemplateDesc restaurantSharing status itemGroupIds
  templateInfo { restaurantId subscriptionId templateId }
  timeSlots { dayOfWeek startTime { hours minutes } endTime { hours minutes } }
  ssdDiscountConfiguration { mov discountCap discountPercentage } } } }"""


def _date(v) -> date | None:
    """Swiggy's start/end: epoch seconds or milliseconds, or an ISO date. None when it is anything else."""
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit()):
            n = float(v)
            return datetime.fromtimestamp(n / 1000 if n > 1e11 else n, IST).date()
        if isinstance(v, str) and len(v) >= 10:
            return date.fromisoformat(v[:10])
    except (ValueError, OSError, OverflowError):
        pass
    return None


def _num(v):
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _segment(v) -> str:
    """Swiggy sends who it is for as a list, e.g. ['All Users']."""
    return (", ".join(str(x) for x in v) if isinstance(v, (list, tuple)) else str(v or ""))[:40]


def _clock(t) -> int | None:
    """{hours, minutes} -> minutes since midnight."""
    try:
        return int(t["hours"]) * 60 + int(t.get("minutes") or 0)
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def parse(payload: dict) -> list[dict]:
    """One row per (outlet, subscription) from the query's answer."""
    subs = (((payload.get("data") or {}).get("ssdSubscriptionDetails") or {}).get("ssdSubscriptionDetails")) or []
    out = []
    for s in subs:
        cfg_ = s.get("ssdDiscountConfiguration") or {}
        slots = [{"day": t.get("dayOfWeek"), "from": _clock(t.get("startTime")), "to": _clock(t.get("endTime"))} for t in s.get("timeSlots") or []]
        ids = {(t.get("restaurantId") and str(t["restaurantId"])): t.get("subscriptionId") for t in s.get("templateInfo") or []}
        for rid in s.get("restaurantIds") or []:
            sub = ids.get(str(rid)) or ids.get(None)
            out.append({
                "rid": str(rid), "subscription_id": str(sub or f"{s.get('tag')}:{s.get('startDate')}:{cfg_.get('discountPercentage')}:{cfg_.get('mov')}")[:80],
                "tag": (s.get("tag") or "")[:80], "user_segment": _segment(s.get("userSegment")), "status": str(s.get("status") or "")[:20],
                "start_date": _date(s.get("startDate")), "end_date": _date(s.get("endDate")),
                "discount_pct": _num(cfg_.get("discountPercentage")), "discount_cap": _num(cfg_.get("discountCap")), "min_order": _num(cfg_.get("mov")),
                "slots": slots, "for_items": bool(s.get("itemGroupIds"))})
    return out


def _fetch(token: str, rids: list[int]) -> list[dict]:
    headers = {"Content-Type": "application/json", "Accept": "application/graphql-response+json, application/json",
               "Origin": ORIGIN, "Referer": ORIGIN + "/", "User-Agent": cfg.user_agent(), "access_token": token}
    resp = net.post(URL, "swiggy partner offers", headers=headers, json={"query": QUERY % ",".join(str(r) for r in rids), "variables": {}},
                    timeout=max(cfg.http_timeout(), 45))
    if resp.status_code in (401, 403):
        raise PermissionError("Swiggy session expired; run `run.py swiggy session` for this account")
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("errors"):
        msg = str(payload["errors"][0].get("message", payload["errors"]))
        if "Invalid Session" in msg or "Unauthorized" in msg:
            raise PermissionError("Swiggy session expired; run `run.py swiggy session` for this account")
        raise RuntimeError(f"Swiggy partner offers: {msg[:200]}")
    return parse(payload)


def due(cur, force: bool) -> bool:
    """Today is one of the read days, or the last read is stale."""
    if force or datetime.now(IST).day in DAYS:
        return True
    cur.execute("SELECT max(seen_at) AS last FROM partner_offers WHERE platform = 'swiggy'")
    last = cur.fetchone()["last"]
    return last is None or (datetime.now(timezone.utc) - last).days >= STALE_DAYS


def save(cur, outlet_id: int, rows: list[dict], now: datetime) -> None:
    """Replace one outlet's list: what came back is active, what did not is switched off."""
    keep = []
    for r in rows:
        keep.append(r["subscription_id"])
        cur.execute("""INSERT INTO partner_offers (outlet_id, platform, subscription_id, tag, user_segment, status, start_date, end_date, discount_pct,
                           discount_cap, min_order, slots, for_items, is_active, seen_at)
                       VALUES (%s, 'swiggy', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, true, %s)
                       ON CONFLICT (outlet_id, platform, subscription_id) DO UPDATE SET tag = EXCLUDED.tag, user_segment = EXCLUDED.user_segment,
                           status = EXCLUDED.status, start_date = EXCLUDED.start_date, end_date = EXCLUDED.end_date, discount_pct = EXCLUDED.discount_pct,
                           discount_cap = EXCLUDED.discount_cap, min_order = EXCLUDED.min_order, slots = EXCLUDED.slots, for_items = EXCLUDED.for_items,
                           is_active = true, seen_at = EXCLUDED.seen_at""",
                    (outlet_id, r["subscription_id"], r["tag"], r["user_segment"], r["status"], r["start_date"], r["end_date"],
                     r["discount_pct"], None if r["discount_cap"] is None else int(r["discount_cap"]), None if r["min_order"] is None else int(r["min_order"]),
                     json.dumps(r["slots"]), r["for_items"], now))
    cur.execute("UPDATE partner_offers SET is_active = false, seen_at = %s WHERE outlet_id = %s AND platform = 'swiggy' AND is_active "
                "AND NOT (subscription_id = ANY(%s))", (now, outlet_id, keep))


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    dry = os.getenv("SWIGGY_T1_DRY_RUN", "").strip() == "1"
    with db.transaction() as cur:
        full = dry or due(cur, force)
        accs = {a: db.get_account(cur, "swiggy", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.swiggy_id AS res_id, b.name AS brand, bo.outlet_name
                       FROM brand_outlets bo JOIN swiggy_outlets s ON s.swiggy_id = bo.swiggy_id
                       JOIN brands b ON b.id = bo.brand_id WHERE bo.is_active AND s.is_active
                         AND (bo.id IN (SELECT outlet_id FROM menu_watches) OR NOT EXISTS (SELECT 1 FROM menu_watches))""")
        stores = cfg.keep_stores(cur.fetchall())  # ONLY_RES_IDS
        if not full:  # not a read day: still read an outlet nobody has read yet (just mapped), so its discounts need no one to ask for them
            cur.execute("SELECT DISTINCT outlet_id FROM partner_offers WHERE platform = 'swiggy'")
            have = {r["outlet_id"] for r in cur.fetchall()}
            stores = [s for s in stores if s["outlet_id"] not in have]
            if not stores:
                log.info("swiggy partner offers: not a read day (%s), the last read is recent and no new outlet; nothing to do", sorted(DAYS))
                return True
            log.info("swiggy partner offers: not a read day, but %s outlet(s) have never been read: reading those", len(stores))
    ok, saved = True, 0
    for label, account in accs.items():
        try:
            creds = db.load_credentials(account)
        except ConfigError as e:
            log.error("swiggy partner offers: %s", e)
            return False
        token = creds.get("access_token")
        if not token:
            log.error("swiggy partner offers: account %s has no access_token; run `run.py swiggy session --account %s`", label, label)
            return False
        listed = {str(o.get("rest_id") if isinstance(o, dict) else o) for o in creds.get("outlets") or []}
        mine = [s for s in stores if s["res_id"] in listed]
        if dry:
            mine = mine[:DRY_OUTLETS]
        if not mine:
            log.info("swiggy partner offers: account %s has no mapped stores", label)
            continue
        by_rid = {s["res_id"]: s for s in mine}
        try:
            got: dict[str, list[dict]] = {rid: [] for rid in by_rid}
            for i in range(0, len(mine), BATCH):
                for r in _fetch(token, [int(s["res_id"]) for s in mine[i:i + BATCH]]):
                    if r["rid"] in got:
                        got[r["rid"]].append(r)
            now = datetime.now(timezone.utc)
            with db.transaction() as cur:
                for rid, rows in got.items():
                    s = by_rid[rid]
                    if dry:
                        print(f"{s['brand']} · {s['outlet_name']} ({rid}): {len(rows)} active discount(s)")
                        for r in rows:
                            print(f"    {r['discount_pct']}% up to ₹{r['discount_cap']} above ₹{r['min_order']} · {r['tag']} · {r['start_date']}..{r['end_date']} "
                                  f"· segment {r['user_segment']!r} · slots {r['slots']}")
                        continue
                    save(cur, s["outlet_id"], rows, now)
                    saved += len(rows)
        except PermissionError as e:
            log.error("swiggy partner offers: %s", e)
            return False
        except Exception as e:
            log.exception("swiggy partner offers account %s failed: %s", label, e)
            ok = False
    log.info("swiggy partner offers: %s discount(s) saved%s", saved, " (dry run: none)" if dry else "")
    return ok
