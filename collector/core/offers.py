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
import re
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import alerts, config as cfg, db
from .common import log

RECHECK_WAIT_SEC = cfg.integer("OFFERS_RECHECK_WAIT_SEC", 20)
REMIND_HOURS = cfg.integer("OFFERS_REMIND_HOURS", 6)  # a missing coupon is mailed again this often until it is back
PERCENT = re.compile(r"(\d{1,2})\s*%(\s*off)?", re.I)
# Bank and card offers (BOBDC125, VISAPLATINUMCC, "10% off with HDFC cards") are the bank's, not the outlet's: never read, stored or alerted.
# OFFERS_IGNORE adds more (a regex on the code or text), e.g. OFFERS_IGNORE=paytm|cred
BANKS = r"hdfc|icici|sbi|axis|kotak|pnb|idfc|rbl|indusind|yes ?bank|citi|amex|visa|master ?card|rupay|federal|au ?bank"
BANK_CODE = re.compile(rf"(?:{BANKS.replace(' ?', '')})\w*|\w*(?:DC|CC)\d*|\w*CARD\w*", re.I)
BANK_TEXT = re.compile(rf"\b(?:bank|cards?|credit|debit|{BANKS})\b", re.I)
IGNORE = re.compile(os.getenv("OFFERS_IGNORE") or r"(?!)", re.I)
PAUSE_SEC = cfg.integer("OFFERS_PAUSE_SEC", 1)  # at least this long between any two calls to the app, so it is never hit in a burst


_last_call = [0.0]


@contextmanager
def paced():
    """Wrap every call to an app in this: it starts no sooner than PAUSE_SEC after the previous one ended, whatever the call is."""
    wait = _last_call[0] + PAUSE_SEC - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    try:
        yield
    finally:
        _last_call[0] = time.monotonic()


def locate(platform: str, row: dict, from_pin, from_text) -> dict | None:
    """Where to stand in the app for an outlet nobody has opened on the Competition page: at its Google pin, else at the app's first
    match for its area and city (the same order the Competition page uses). Saved in the table that page reads, so it is looked up
    once. None when the outlet has nothing to search by, or the app doesn't serve the place found.
    from_pin(lat, lng, title, address) and from_text(query) return a spot {lat, lng, city_id, serviceable, title, address, ...}."""
    name = f'{row["brand"]} {row["outlet_name"]}'
    if row["pin_lat"] is not None:
        spot, how = from_pin(row["pin_lat"], row["pin_lng"], row["pin_name"] or "", row["pin_address"] or ""), "Google pin"
    else:
        area, city = (row["area"] or "").strip(), (row["city"] or "").strip()
        if not (area or city):  # an outlet name alone could match a street in any city
            log.warning("%s offers: %s has no Google listing, area or city to find it by; skipped (add one, or open its Competition page)", platform, name)
            return None
        query = " ".join(x for x in (area or row["outlet_name"], city) if x)
        spot, how = from_text(query), f'search for "{query}"'
    if not spot or not spot.get("serviceable"):
        log.warning("%s offers: %s: no place the app serves found by %s; skipped (set it on its Competition page)", platform, name, how)
        return None
    with db.transaction() as cur:
        cur.execute("""INSERT INTO competition_marketspot (created_at, updated_at, outlet_id, platform, title, address, lat, lng, city_id, details)
                       VALUES (now(), now(), %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (outlet_id, platform) DO NOTHING""",
                    (row["outlet_id"], platform, (spot.get("title") or name)[:255], spot.get("address") or "", spot["lat"], spot["lng"],
                     str(spot.get("city_id") or "")[:20], json.dumps(spot)))
    log.info("%s offers: %s placed at %s (%s, %.4f, %.4f) by %s", platform, name, spot.get("title") or "?", spot.get("address") or "",
             spot["lat"], spot["lng"], how)
    return spot


def is_bank(offer: dict) -> bool:
    """A bank or card offer, which the page and alerts leave out."""
    code, text = (offer.get("code") or "").strip(), offer.get("text") or ""
    return bool(code and (BANK_CODE.fullmatch(code) or IGNORE.search(code))) or bool(BANK_TEXT.search(text) or IGNORE.search(text))


def key(offer: dict) -> str:
    """What makes an offer the same offer on the next check."""
    said = (offer.get("code") or offer.get("text") or "").strip()
    if m := PERCENT.fullmatch(said):
        return f"{m[1]}%"
    return (offer.get("code") or "").strip().upper() or " ".join((offer.get("text") or "").lower().split())


def running_keys(offers: list[dict]) -> set:
    """Every key the offers on a listing answer to: each one's own, and the percentage it takes off (an expected "50%" means any
    50% off offer). Same as the site's Discounts page."""
    return {key(o) for o in offers} | {key({"text": o["text"]}) for o in offers if o.get("text")} | {f"{n}%" for o in offers for n in re.findall(r"(?<!\d)(\d{1,2})\s*%\s*off", o.get("text") or "", re.I)}


def clean(offers: list[dict]) -> list[dict]:
    """One entry per offer, in the order shown, with blank ones dropped."""
    seen, out = set(), []
    for o in offers or []:
        o = {"text": " ".join((o.get("text") or "").split()), "code": (o.get("code") or "").strip()}
        k = key(o)
        if k and k not in seen and not is_bank(o):
            seen.add(k)
            out.append(o)
    return out


def diff(before: list[dict], now: list[dict]) -> tuple[list[dict], list[dict]]:
    """(added, removed): the offers in `now` that were not in `before`, and the other way round."""
    old, new = {key(o): o for o in before}, {key(o): o for o in now}
    return [o for k, o in new.items() if k not in old], [o for k, o in old.items() if k not in new]


def targets(platform: str, find_spot=None) -> list[dict]:
    """Our active outlets that have a listing on this app and a spot to read it from, limited to the restaurants picked on the
    site (Choose restaurants). Nothing picked means every outlet, so coupon alerts never stop just because no one has chosen yet:
    {outlet_id, name, res_id, lat, lng, city_id, city}. find_spot(row) is asked for outlets with no saved spot yet."""
    column = {"zomato": "zomato_res_id", "swiggy": "swiggy_id"}[platform]
    with db.transaction() as cur:
        cur.execute(f"""SELECT bo.id AS outlet_id, b.name AS brand, bo.outlet_name, bo.area, bo.city, bo.{column} AS res_id,
                               s.lat, s.lng, s.city_id, s.details,
                               p.lat AS pin_lat, p.lng AS pin_lng, p.name AS pin_name, p.address AS pin_address
                        FROM brand_outlets bo JOIN brands b ON b.id = bo.brand_id
                        LEFT JOIN competition_marketspot s ON s.outlet_id = bo.id AND s.platform = %s
                        LEFT JOIN competition_outletplace op ON op.outlet_id = bo.id
                        LEFT JOIN competition_place p ON p.place_id = op.place_id
                        WHERE bo.is_active AND bo.{column} IS NOT NULL
                          AND (bo.id IN (SELECT outlet_id FROM menu_watches) OR NOT EXISTS (SELECT 1 FROM menu_watches))
                        ORDER BY bo.id""", (platform,))
        rows = cfg.keep_stores(cur.fetchall())  # --res-id / ONLY_RES_IDS: just these listings
    out = []
    for r in rows:
        if not str(r["res_id"]).isdigit():  # demo or still-being-set-up ids are not real listings
            log.info("%s offers: %s %s has no numeric listing id (%s); skipped", platform, r["brand"], r["outlet_name"], r["res_id"])
            continue
        if r["lat"] is None:
            spot = None
            if find_spot:
                try:
                    spot = find_spot(r)
                except PermissionError:
                    raise
                except Exception as e:  # tried again on the next pass
                    log.warning("%s offers: could not find a location for %s %s: %s", platform, r["brand"], r["outlet_name"], e)
            if not spot:
                continue
            r = {**r, "lat": spot["lat"], "lng": spot["lng"], "city_id": str(spot.get("city_id") or ""), "details": spot}
        details = r["details"] if isinstance(r["details"], dict) else {}
        out.append({"outlet_id": r["outlet_id"], "name": " · ".join(x for x in (r["brand"], r["outlet_name"], r["area"]) if x),
                    "res_id": str(r["res_id"]), "lat": r["lat"], "lng": r["lng"], "city_id": r["city_id"] or "", "city": details.get("city", "")})
    return out


def why_not_read(platform: str, wanted: set) -> list[str]:
    """For --res-id ids that targets() did not return: the reason, in words (used by --show-raw so an empty run is not silent)."""
    column = {"zomato": "zomato_res_id", "swiggy": "swiggy_id"}[platform]
    out = []
    with db.transaction() as cur:
        cur.execute("SELECT EXISTS (SELECT 1 FROM menu_watches) AS picked")
        picked = cur.fetchone()["picked"]
        for rid in sorted(wanted):
            cur.execute(f"""SELECT bo.id, bo.is_active, bo.outlet_name,
                                   EXISTS (SELECT 1 FROM menu_watches w WHERE w.outlet_id = bo.id) AS watched,
                                   EXISTS (SELECT 1 FROM competition_marketspot s WHERE s.outlet_id = bo.id AND s.platform = %s) AS has_spot
                            FROM brand_outlets bo WHERE bo.{column} = %s""", (platform, rid))
            rows = cur.fetchall()
            if not rows:
                out.append(f"{rid}: no outlet of ours is mapped to this {platform} id")
            for r in rows:
                if not r["is_active"]:
                    out.append(f"{rid}: outlet {r['id']} ({r['outlet_name']}) is not active")
                elif picked and not r["watched"]:
                    out.append(f"{rid}: outlet {r['id']} ({r['outlet_name']}) is not among the restaurants chosen on the Menu & Discounts page (Choose restaurants)")
                elif not r["has_spot"]:
                    out.append(f"{rid}: outlet {r['id']} ({r['outlet_name']}) has no saved location on {platform} yet")
                else:
                    out.append(f"{rid}: outlet {r['id']} ({r['outlet_name']}) looks readable; the location lookup may have failed (see the log)")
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
    running = running_keys(offers)
    due = []
    with db.transaction() as cur:
        cur.execute("SELECT id, key, code, text, last_alerted_at FROM expected_offers WHERE outlet_id = %s AND platform = %s AND is_active",
                    (target["outlet_id"], platform))
        for e in cur.fetchall():
            if is_bank(e):  # a bank offer that was expected before this rule: never mailed
                continue
            if e["key"] in running:
                if e["last_alerted_at"]:
                    cur.execute("UPDATE expected_offers SET last_alerted_at = NULL WHERE id = %s", (e["id"],))
            elif not e["last_alerted_at"] or (now - e["last_alerted_at"]).total_seconds() >= REMIND_HOURS * 3600:
                due.append({"code": e["code"], "text": e["text"]})
                cur.execute("UPDATE expected_offers SET last_alerted_at = %s WHERE id = %s", (now, e["id"]))
    return due


# The menu page lists only the best few offers for the customer account the collector uses; the rest (FLAT125...) show in the cart. So a
# discount set up on the partner dashboard that is not on the menu page is information, not proof of a fault: no alert unless this is 1.
PARTNER_ALERTS = os.getenv("OFFERS_PARTNER_ALERTS", "0").strip() == "1"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _on_now(slots: list[dict], when: datetime) -> bool | None:
    """Whether the discount's time slots cover `when` (India time); no slots means always. None when a slot cannot be read with certainty."""
    if not slots:
        return True
    for s in slots:
        day, start, end = s.get("day"), s.get("from"), s.get("to")
        if not isinstance(day, str) or day.strip()[:3].lower() not in WEEKDAYS or start is None or end is None:
            return None
        if day.strip()[:3].lower() == WEEKDAYS[when.weekday()]:
            minute = when.hour * 60 + when.minute
            if start <= minute < (end or 24 * 60) or (end and end < start and (minute >= start or minute < end)):
                return True
    return False


def partner_missing(platform: str, target: dict, offers: list[dict], now: datetime) -> list[dict]:
    """Discounts the outlet has set up on the partner dashboard, that should be on right now, and are not on the customer app. Same
    reminder rule as `missing`. Judged: a percentage (1 to 100) and a flat amount (Swiggy sends it in paise: 15000 = Rs 150), for all users,
    on all items. It counts as showing when the customer app has the partner's code; failing that, an offer of the same size, but only when
    no other discount of this outlet has that size (three 60% discounts must each be found by their own code). The result is kept on the row
    (showing, compared_at) for the Discounts page. Anything not judged is left alone. Mails only when OFFERS_PARTNER_ALERTS=1."""
    local = now.astimezone(timezone(timedelta(minutes=cfg.timezone_offset_minutes())))
    running = running_keys(offers)
    texts = " ".join((o.get("text") or "") for o in offers).lower()
    judged, due = [], []
    with db.transaction() as cur:
        cur.execute("""SELECT id, tag, discount_pct, discount_cap, min_order, start_date, end_date, slots, user_segment, status, for_items, last_alerted_at
                       FROM partner_offers WHERE outlet_id = %s AND platform = %s AND is_active""", (target["outlet_id"], platform))
        for p in cur.fetchall():
            pct = float(p["discount_pct"]) if p["discount_pct"] is not None else None
            flat = pct is not None and pct > 100 and not p["discount_cap"] and pct % 100 == 0  # paise, a whole rupee amount
            size = f"{int(pct)}%" if pct is not None and 0 < pct <= 100 and pct == int(pct) else f"flat ₹{int(pct // 100)}" if flat else None
            live = size is not None and (p["status"] or "ACTIVE").upper() == "ACTIVE" and not p["for_items"] \
                and (p["user_segment"] or "ALL").upper().replace("_", " ") in ("ALL", "ALL USERS") \
                and not (p["start_date"] and local.date() < p["start_date"]) and not (p["end_date"] and local.date() > p["end_date"]) \
                and _on_now(p["slots"] or [], local) is True
            if live:
                judged.append((p, pct, size))
            else:
                cur.execute("UPDATE partner_offers SET showing = NULL, compared_at = %s WHERE id = %s", (now, p["id"]))
        same = {}
        for _, _, size in judged:
            same[size] = same.get(size, 0) + 1
        for p, pct, size in judged:
            by_code = bool((p["tag"] or "").strip()) and p["tag"].strip().upper() in running
            by_size = same[size] == 1 and (size in running if size.endswith("%") else bool(re.search(rf"flat\s*₹\s*{int(pct // 100)}\s*off", texts)))
            shown = by_code or by_size
            cur.execute("UPDATE partner_offers SET showing = %s, compared_at = %s WHERE id = %s", (shown, now, p["id"]))
            if not PARTNER_ALERTS:
                continue
            if shown:
                if p["last_alerted_at"]:
                    cur.execute("UPDATE partner_offers SET last_alerted_at = NULL WHERE id = %s", (p["id"],))
            elif not p["last_alerted_at"] or (now - p["last_alerted_at"]).total_seconds() >= REMIND_HOURS * 3600:
                label = (f"{int(pct)}% OFF" if size.endswith("%") else f"FLAT ₹{int(pct // 100)} OFF") + (f" UPTO ₹{p['discount_cap']}" if p["discount_cap"] else "") + (f" ABOVE ₹{p['min_order']}" if p["min_order"] else "")
                due.append({"code": (p["tag"] or "").strip(), "text": f"{label} (set on the partner dashboard)"})
                cur.execute("UPDATE partner_offers SET last_alerted_at = %s WHERE id = %s", (now, p["id"]))
    return due


def still_set_up(platform: str, outlet_id: int, offers: list[dict], now: datetime) -> set:
    """Codes of these offers that the partner dashboard still has active today. The menu page shows only a few offers and changes which
    ones between reads, so an offer that leaves it is not removed while the outlet still has it set up."""
    codes = {(o.get("code") or "").strip().upper() for o in offers} - {""}
    if not codes:
        return set()
    today = now.astimezone(timezone(timedelta(minutes=cfg.timezone_offset_minutes()))).date()
    with db.transaction() as cur:
        cur.execute("""SELECT DISTINCT upper(tag) AS tag FROM partner_offers WHERE outlet_id = %s AND platform = %s AND is_active
                       AND upper(tag) = ANY(%s) AND (start_date IS NULL OR start_date <= %s) AND (end_date IS NULL OR end_date >= %s)""",
                    (outlet_id, platform, list(codes), today, today))
        return {r["tag"] for r in cur.fetchall()}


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
    # WhatsApp only for what is missing or gone; new offers stay in the mail
    alerts.ops_whatsapp("Offers missing", platform.title(), [(c.get("outlet_id"), f"{c['name']}: {_label(o)} ({how})") for c in changes
                        for how, offers in (("not running", c.get("missing", [])), ("removed", c["removed"])) for o in offers])


def run(platform: str, read, find_spot=None) -> bool:
    """One pass. read(target) -> the offers [{text, code}] the app shows for that outlet; it raises for anything it could not read."""
    todo = targets(platform, find_spot)
    if not todo:
        log.info("%s offers: no outlets with a listing and a location", platform)
        return True
    ok, changes, read_count = True, [], 0

    def read_paced(t: dict) -> list[dict]:
        with paced():
            return read(t)

    for t in todo:
        try:
            offers = clean(read_paced(t))
            was = previous(platform, t["outlet_id"])
            if was and diff(was, offers)[1]:  # something looks gone: read again, and call it gone only if both reads lack it
                time.sleep(RECHECK_WAIT_SEC)
                offers = clean(offers + clean(read_paced(t)))
            now = datetime.now(timezone.utc)
            added, removed, _ = save(platform, t, offers, now)
            if removed:
                kept = still_set_up(platform, t["outlet_id"], removed, now)
                if kept:
                    log.info("%s offers %s: %s left the menu page but are still set up on the partner dashboard; not called removed", platform, t["name"], sorted(kept))
                removed = [o for o in removed if (o.get("code") or "").strip().upper() not in kept]
            read_count += 1
            if os.getenv("OFFERS_SEED"):
                log.info("%s offers %s: %s offer(s) added to the expected list", platform, t["name"], seed(platform, t, offers))
                continue
            gone = missing(platform, t, offers, now) + (partner_missing(platform, t, offers, now) if platform == "swiggy" else [])
            if added or removed or gone:
                log.info("%s offers %s: +%s -%s missing %s", platform, t["name"], [_label(o) for o in added], [_label(o) for o in removed], [_label(o) for o in gone])
                changes.append({"outlet_id": t["outlet_id"], "name": t["name"], "added": added, "removed": removed, "missing": gone})
        except PermissionError:
            raise
        except Exception as e:  # one outlet failing must not stop the rest
            log.error("%s offers %s (%s): %s", platform, t["name"], t["res_id"], e)
            ok = False
    if not os.getenv("OFFERS_SEED"):
        alert(platform, changes)
    log.info("%s offers: %s of %s outlets read, %s changed", platform, read_count, len(todo), len(changes))
    return ok
