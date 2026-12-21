"""Live coupons on the Zomato and Swiggy customer apps, for our own outlets: what each listing shows right now, kept
in outlet_offers, with every offer that appeared or vanished between two checks in offer_changes.

A coupon that disappears from a listing (the platform pulled it, or its budget ran out) otherwise goes unnoticed until
sales drop. Each pass reads every mapped outlet's page the way a customer's phone does, standing at the outlet's own
spot, compares it with the last pass and emails ops what was removed. Run it every 2 hours:

    python run.py all offers --every 120

An offer is told apart by its code, or by its text when it has none (e.g. 'Items starting at ₹99'). A removal is only
believed after a second read a few seconds later still lacks it, because the apps sometimes answer with a thin page."""

import html
import json
import os
import time
from datetime import datetime, timezone

from . import alerts, config as cfg, db
from .common import log

RECHECK_WAIT_SEC = cfg.integer("OFFERS_RECHECK_WAIT_SEC", 20)
REMIND_HOURS = cfg.integer("OFFERS_REMIND_HOURS", 6)  # a missing coupon is mailed again this often until it is back
PAUSE_SEC = cfg.integer("OFFERS_PAUSE_SEC", 1)  # at least this long between any two calls to the app, so it is never hit in a burst


def key(offer: dict) -> str:
    """What makes an offer the same offer on the next check."""
    return (offer.get("code") or "").strip().upper() or " ".join((offer.get("text") or "").lower().split())


def clean(offers: list[dict]) -> list[dict]:
    """One entry per offer, in the order shown, with blank ones dropped."""
    seen, out = set(), []
    for o in offers or []:
        o = {"text": " ".join((o.get("text") or "").split()), "code": (o.get("code") or "").strip()}
        k = key(o)
        if k and k not in seen:
            seen.add(k)
            out.append(o)
    return out


def diff(before: list[dict], now: list[dict]) -> tuple[list[dict], list[dict]]:
    """(added, removed): the offers in `now` that were not in `before`, and the other way round."""
    old, new = {key(o): o for o in before}, {key(o): o for o in now}
    return [o for k, o in new.items() if k not in old], [o for k, o in old.items() if k not in new]


def targets(platform: str) -> list[dict]:
    """Our active outlets that have a listing on this app and a spot to read it from:
    {outlet_id, name, res_id, lat, lng, city_id, city}."""
    column = {"zomato": "zomato_res_id", "swiggy": "swiggy_id"}[platform]
    with db.transaction() as cur:
        cur.execute(f"""SELECT bo.id AS outlet_id, b.name AS brand, bo.outlet_name, bo.area, bo.{column} AS res_id,
                               s.lat, s.lng, s.city_id, s.details
                        FROM brand_outlets bo JOIN brands b ON b.id = bo.brand_id
                        LEFT JOIN competition_marketspot s ON s.outlet_id = bo.id AND s.platform = %s
                        WHERE bo.is_active AND bo.{column} IS NOT NULL ORDER BY bo.id""", (platform,))
        rows = cur.fetchall()
    out = []
    for r in rows:
        if not str(r["res_id"]).isdigit():  # demo or still-being-set-up ids are not real listings
            log.info("%s offers: %s %s has no numeric listing id (%s); skipped", platform, r["brand"], r["outlet_name"], r["res_id"])
            continue
        if r["lat"] is None:
            log.warning("%s offers: %s %s has no spot yet (open its Competition page once); skipped", platform, r["brand"], r["outlet_name"])
            continue
        details = r["details"] if isinstance(r["details"], dict) else {}
        out.append({"outlet_id": r["outlet_id"], "name": " · ".join(x for x in (r["brand"], r["outlet_name"], r["area"]) if x),
                    "res_id": str(r["res_id"]), "lat": r["lat"], "lng": r["lng"], "city_id": r["city_id"] or "", "city": details.get("city", "")})
    return out


def save(platform: str, target: dict, offers: list[dict], now: datetime) -> tuple[list[dict], list[dict], bool]:
    """Store one reading. Returns (added, removed, first): first is True when this outlet had never been read, so
    there is nothing to compare with and nothing is reported."""
    with db.transaction() as cur:
        cur.execute("SELECT id, offers FROM outlet_offers WHERE outlet_id = %s AND platform = %s", (target["outlet_id"], platform))
        row = cur.fetchone()
        before = clean(row["offers"]) if row else []
        added, removed = diff(before, offers) if row else ([], [])
        if row:
            cur.execute("""UPDATE outlet_offers SET offers = %s, res_id = %s, checked_at = %s,
                           changed_at = CASE WHEN %s THEN %s ELSE changed_at END WHERE id = %s""",
                        (json.dumps(offers), target["res_id"], now, bool(added or removed), now, row["id"]))
        else:
            cur.execute("""INSERT INTO outlet_offers (outlet_id, platform, res_id, offers, checked_at, changed_at)
                           VALUES (%s, %s, %s, %s, %s, NULL)""", (target["outlet_id"], platform, target["res_id"], json.dumps(offers), now))
        for kind, offs in (("added", added), ("removed", removed)):
            for o in offs:
                cur.execute("INSERT INTO offer_changes (outlet_id, platform, kind, code, text, seen_at) VALUES (%s, %s, %s, %s, %s, %s)",
                            (target["outlet_id"], platform, kind, o["code"][:60], o["text"][:300], now))
    return added, removed, row is None


def seed(platform: str, target: dict, offers: list[dict]) -> int:
    """Add what is running now to the outlet's expected list (never removes anything). Returns how many were new."""
    added = 0
    with db.transaction() as cur:
        for o in offers:
            cur.execute("""INSERT INTO expected_offers (outlet_id, platform, key, code, text, is_active)
                           VALUES (%s, %s, %s, %s, %s, true) ON CONFLICT (outlet_id, platform, key) DO NOTHING""",
                        (target["outlet_id"], platform, key(o)[:300], o["code"][:60], o["text"][:300]))
            added += cur.rowcount
    return added


def missing(platform: str, target: dict, offers: list[dict], now: datetime) -> list[dict]:
    """Expected offers that are not on the listing and are due a mail (never mailed, or not for REMIND_HOURS). Marks them mailed;
    an expected offer that is back has its mailed time cleared, so a later loss is mailed at once."""
    running = {key(o) for o in offers}
    due = []
    with db.transaction() as cur:
        cur.execute("SELECT id, key, code, text, last_alerted_at FROM expected_offers WHERE outlet_id = %s AND platform = %s AND is_active",
                    (target["outlet_id"], platform))
        for e in cur.fetchall():
            if e["key"] in running:
                if e["last_alerted_at"]:
                    cur.execute("UPDATE expected_offers SET last_alerted_at = NULL WHERE id = %s", (e["id"],))
            elif not e["last_alerted_at"] or (now - e["last_alerted_at"]).total_seconds() >= REMIND_HOURS * 3600:
                due.append({"code": e["code"], "text": e["text"]})
                cur.execute("UPDATE expected_offers SET last_alerted_at = %s WHERE id = %s", (now, e["id"]))
    return due


def previous(platform: str, outlet_id: int) -> list[dict]:
    with db.transaction() as cur:
        cur.execute("SELECT offers FROM outlet_offers WHERE outlet_id = %s AND platform = %s", (outlet_id, platform))
        row = cur.fetchone()
    return clean(row["offers"]) if row else []


def _label(o: dict) -> str:
    return f'{o["code"]}: {o["text"]}' if o["code"] and o["text"] else o["code"] or o["text"]


def alert(platform: str, changes: list[dict]) -> None:
    """changes: {name, added, removed}. Mail ops (ALERT_OPS_EMAILS) what vanished, and what appeared, since the last check."""
    changes = [{**c, "removed": [o for o in c["removed"] if key(o) not in {key(m) for m in c.get("missing", [])}]} for c in changes]
    changes = [c for c in changes if c["added"] or c["removed"] or c.get("missing")]
    if not changes:
        return
    to = [e.strip() for e in os.getenv("ALERT_OPS_EMAILS", "").split(",") if e.strip()]
    gone = sum(len(c["removed"]) + len(c.get("missing", [])) for c in changes)
    new = sum(len(c["added"]) for c in changes)
    rows = ""
    for c in changes:
        for o in c.get("missing", []):
            rows += f'<tr><td style="padding:6px 10px;border:1px solid #d0d7de">{html.escape(c["name"])}</td><td style="padding:6px 10px;border:1px solid #d0d7de;color:#c9302c"><b>Not running</b></td><td style="padding:6px 10px;border:1px solid #d0d7de">{html.escape(_label(o))}</td></tr>'
        for o in c["removed"]:
            rows += f'<tr><td style="padding:6px 10px;border:1px solid #d0d7de">{html.escape(c["name"])}</td><td style="padding:6px 10px;border:1px solid #d0d7de;color:#c9302c"><b>Removed</b></td><td style="padding:6px 10px;border:1px solid #d0d7de">{html.escape(_label(o))}</td></tr>'
        for o in c["added"]:
            rows += f'<tr><td style="padding:6px 10px;border:1px solid #d0d7de">{html.escape(c["name"])}</td><td style="padding:6px 10px;border:1px solid #d0d7de;color:#12a150">Added</td><td style="padding:6px 10px;border:1px solid #d0d7de">{html.escape(_label(o))}</td></tr>'
    page = (f'<div style="font-family:Arial,sans-serif;max-width:900px"><h2>{platform.title()} offers changed</h2>'
            f'<p style="color:#57606a">{gone} missing or removed, {new} added across {len(changes)} outlet(s) since the last check · {time.strftime("%d %b %Y %H:%M")}</p>'
            f'<table style="border-collapse:collapse;font-size:13px;width:100%"><tr><th style="text-align:left;padding:6px 10px;background:#f6f8fa;border:1px solid #d0d7de">Outlet</th>'
            f'<th style="text-align:left;padding:6px 10px;background:#f6f8fa;border:1px solid #d0d7de">Change</th><th style="text-align:left;padding:6px 10px;background:#f6f8fa;border:1px solid #d0d7de">Offer</th></tr>{rows}</table>'
            f'<p style="color:#57606a">Read from the customer app, as a customer near the outlet sees it. A removed offer may be a platform pulling it or its budget running out: check the offers page of the partner dashboard.</p></div>')
    subject = f"[SocialSpork] {platform.title()}: {gone} offer(s) missing or removed" if gone else f"[SocialSpork] {platform.title()}: {new} new offer(s)"
    alerts.send_email(to, subject, page)


def run(platform: str, read) -> bool:
    """One pass. read(target) -> the offers [{text, code}] the app shows for that outlet; it raises for anything it could not read."""
    todo = targets(platform)
    if not todo:
        log.info("%s offers: no outlets with a listing and a spot", platform)
        return True
    ok, changes, read_count = True, [], 0
    last_call = [0.0]

    def paced(t: dict) -> list[dict]:
        """read(t), but never sooner than PAUSE_SEC after the previous call: every call goes through here, seeding and re-reads included."""
        wait = last_call[0] + PAUSE_SEC - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        try:
            return read(t)
        finally:
            last_call[0] = time.monotonic()

    for t in todo:
        try:
            offers = clean(paced(t))
            was = previous(platform, t["outlet_id"])
            if was and diff(was, offers)[1]:  # something looks gone: read again, and call it gone only if both reads lack it
                time.sleep(RECHECK_WAIT_SEC)
                offers = clean(offers + clean(paced(t)))
            now = datetime.now(timezone.utc)
            added, removed, _ = save(platform, t, offers, now)
            read_count += 1
            if os.getenv("OFFERS_SEED"):
                log.info("%s offers %s: %s offer(s) added to the expected list", platform, t["name"], seed(platform, t, offers))
                continue
            gone = missing(platform, t, offers, now)
            if added or removed or gone:
                log.info("%s offers %s: +%s -%s missing %s", platform, t["name"], [_label(o) for o in added], [_label(o) for o in removed], [_label(o) for o in gone])
                changes.append({"name": t["name"], "added": added, "removed": removed, "missing": gone})
        except PermissionError:
            raise
        except Exception as e:  # one outlet failing must not stop the rest
            log.error("%s offers %s (%s): %s", platform, t["name"], t["res_id"], e)
            ok = False
    if not os.getenv("OFFERS_SEED"):
        alert(platform, changes)
    log.info("%s offers: %s of %s outlets read, %s changed", platform, read_count, len(todo), len(changes))
    return ok
