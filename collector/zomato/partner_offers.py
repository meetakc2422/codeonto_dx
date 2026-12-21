"""Zomato partner-app offers (the discounts each outlet has SET UP) -> partner_offers, for the Zomato ids mapped to the restaurants chosen on the site's Menu & Discounts page (every mapped one while none is chosen).

Asks the merchant app's offers screen (merchant-gw/app/offers/child/track, tab "active") one outlet at a time with the merchant-app login
saved on the Sessions page (Merchant app column). The screen lists campaigns for at most 10 restaurants, so each call names just the outlet.
Each campaign card reads, in order: its kind (Flat Discount, Base Offer, Deal of the Hour ...), its wording ("Flat ₹3000 off above ₹19999",
"Flat 20% off"), its status (ACTIVE), the outlet line, and sometimes "From 02 Dec 2026 to 01 Jan 2031". Zomato offers have no coupon code.

Reads everything on the 1st, 11th and 21st (PARTNER_OFFERS_DAYS) or when the last read is 11+ days old; on other days only outlets never read.
    python run.py zomato partner_offers --force           read everything now
    python run.py zomato partner_offers --dry-run --res-id 22653896   print what it understands for one outlet, save nothing
    add --show-raw to print the raw texts as well
Zomato offers are saved and listed on the Discounts page but not yet compared with the customer app (their wording differs): showing stays empty.
"""

import os
import re
from datetime import date, datetime, timedelta, timezone

import requests

from core import config as cfg, db
from core import offers as core_offers
from core.common import ConfigError, log, require_env

URL = cfg.text("ZOMATO_PARTNER_OFFERS_URL", "https://api.zomato.com/merchant-gw/app/offers/child/track")
TAB = cfg.text("ZOMATO_PARTNER_OFFERS_TAB", "active")
IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
DAYS = {int(d) for d in (os.getenv("PARTNER_OFFERS_DAYS") or "1,11,21").split(",") if d.strip().isdigit()}
STALE_DAYS = 11
DRY_OUTLETS = cfg.integer("ZOMATO_PARTNER_OFFERS_DRY_OUTLETS", 3)
STATUSES = {"ACTIVE", "SCHEDULED", "STOPPED", "REJECTED", "PAUSED", "EXPIRED", "APPROVAL PENDING"}


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


def fetch(headers: dict, res_id: str, all_ids: list[str] | None = None) -> dict:
    """The offers screen as the app asks for it. It lists campaigns for at most 10 restaurants ("Please select up to 10 restaurants to
    view campaign performance"), so it is asked about the one outlet it is opened from, or the few given."""
    ids = [str(x) for x in (all_ids or [res_id])][:10]
    body = {"res_filters": [{"category_name": "restaurant", "selected_values": ids}], "campaign_tab": TAB, "res_id": str(res_id)}
    with core_offers.paced():
        r = requests.post(URL, headers={**headers, "content-type": "application/json; charset=UTF-8"}, json=body, timeout=cfg.http_timeout())
    if r.status_code in (401, 403):
        raise PermissionError(f"Zomato merchant-app login rejected ({r.status_code}): paste a fresh request in the Merchant app column on the Sessions page")
    r.raise_for_status()
    return r.json()


def texts(o, out=None) -> list[str]:
    """Every 'text' in the reply, in screen order, repeats kept."""
    out = [] if out is None else out
    if isinstance(o, dict):
        if isinstance(o.get("text"), str) and o["text"].strip():
            out.append(o["text"].strip())
        for v in o.values():
            texts(v, out)
    elif isinstance(o, list):
        for v in o:
            texts(v, out)
    return out


def _n(s) -> int | None:
    return int(str(s).replace(",", "")) if s not in (None, "") else None


def discount(title: str) -> dict | None:
    """{pct, cap, min_order} from a campaign's wording; a flat amount is kept in paise (₹3000 -> 300000), as the Swiggy rows do."""
    t = " ".join(title.split())
    if m := re.fullmatch(r"flat\s*₹\s*([\d,]+)\s*off(?:\s+above\s*₹\s*([\d,]+))?", t, re.I):
        return {"pct": _n(m.group(1)) * 100, "cap": 0, "min_order": _n(m.group(2)) or 0}
    if m := re.fullmatch(r"(?:flat\s*)?(\d{1,2})\s*%\s*off(?:\s+up\s*to\s*₹\s*([\d,]+))?(?:\s+above\s*₹\s*([\d,]+))?", t, re.I):
        return {"pct": int(m.group(1)), "cap": _n(m.group(2)) or 0, "min_order": _n(m.group(3)) or 0}
    return None


def _day(s: str) -> date | None:
    try:
        return datetime.strptime(s.strip(), "%d %b %Y").date()
    except ValueError:
        return None


def parse(resp: dict) -> list[dict]:
    """One row per ACTIVE campaign card: {subscription_id, tag, title, status, start_date, end_date, discount_pct, discount_cap, min_order}.
    A card is found by its status line; the wording is the line before it and the kind the line before that."""
    t = texts(resp)
    out = []
    for i, line in enumerate(t):
        if line not in STATUSES or i < 2:
            continue
        end = next((j for j in range(i + 1, len(t)) if t[j] == "Manage offer"), len(t))
        dates = next((re.fullmatch(r"From\s+(.+?)\s+to\s+(.+)", x) for x in t[i + 1:end] if re.fullmatch(r"From\s+(.+?)\s+to\s+(.+)", x)), None)
        kind, title = t[i - 2], t[i - 1]
        d = discount(title) or {}
        start, stop = (_day(dates.group(1)), _day(dates.group(2))) if dates else (None, None)
        out.append({"subscription_id": f"{kind}:{title}:{start or ''}"[:80], "tag": kind[:80], "title": title, "status": line[:20],
                    "start_date": start, "end_date": stop, "discount_pct": d.get("pct"), "discount_cap": d.get("cap"), "min_order": d.get("min_order")})
    return out


def due(cur, force: bool) -> bool:
    if force or datetime.now(IST).day in DAYS:
        return True
    cur.execute("SELECT max(seen_at) AS last FROM partner_offers WHERE platform = 'zomato'")
    last = cur.fetchone()["last"]
    return last is None or (datetime.now(timezone.utc) - last).days >= STALE_DAYS


def save(cur, outlet_id: int, rows: list[dict], now: datetime) -> int:
    """Replace one outlet's list: the ACTIVE campaigns that came back are on, any other is switched off."""
    keep = []
    for r in rows:
        if r["status"] != "ACTIVE":
            continue
        keep.append(r["subscription_id"])
        cur.execute("""INSERT INTO partner_offers (outlet_id, platform, subscription_id, tag, user_segment, status, start_date, end_date, discount_pct,
                           discount_cap, min_order, slots, for_items, is_active, seen_at)
                       VALUES (%s, 'zomato', %s, %s, '', %s, %s, %s, %s, %s, %s, '[]', false, true, %s)
                       ON CONFLICT (outlet_id, platform, subscription_id) DO UPDATE SET tag = EXCLUDED.tag, status = EXCLUDED.status,
                           start_date = EXCLUDED.start_date, end_date = EXCLUDED.end_date, discount_pct = EXCLUDED.discount_pct,
                           discount_cap = EXCLUDED.discount_cap, min_order = EXCLUDED.min_order, is_active = true, seen_at = EXCLUDED.seen_at""",
                    (outlet_id, r["subscription_id"], r["tag"], r["status"], r["start_date"], r["end_date"], r["discount_pct"], r["discount_cap"],
                     r["min_order"], now))
    cur.execute("UPDATE partner_offers SET is_active = false, seen_at = %s WHERE outlet_id = %s AND platform = 'zomato' AND is_active "
                "AND NOT (subscription_id = ANY(%s))", (now, outlet_id, keep))
    return len(keep)


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    require_env("SOCIALSPORK_DATABASE_URL")
    dry = os.getenv("SWIGGY_T1_DRY_RUN", "").strip() == "1"
    raw = os.getenv("SHOW_RAW") == "1"
    ok, saved = True, 0
    for label in accounts:
        with db.transaction() as cur:
            acc = db.get_account(cur, "zomato", label)
            full = dry or due(cur, force)
            cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, b.name AS brand, bo.outlet_name
                           FROM brand_outlets bo JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id JOIN brands b ON b.id = bo.brand_id
                           WHERE bo.is_active AND z.is_active AND z.account_id = %s
                             AND (bo.id IN (SELECT outlet_id FROM menu_watches) OR NOT EXISTS (SELECT 1 FROM menu_watches))
                           ORDER BY bo.id""", (acc["id"],))
            stores = cfg.keep_stores(cur.fetchall())
            if not full:  # not a read day: still read outlets nobody has read yet
                cur.execute("SELECT DISTINCT outlet_id FROM partner_offers WHERE platform = 'zomato'")
                have = {r["outlet_id"] for r in cur.fetchall()}
                stores = [s for s in stores if s["outlet_id"] not in have]
        saved_login = db.load_session(acc, "merchant_app")
        if not saved_login or not saved_login.get("headers"):
            log.warning("zomato partner offers %s: no merchant-app login saved (Sessions page, Merchant app column); skipped", label)
            continue
        if dry and not os.getenv("ONLY_RES_IDS"):
            stores = stores[:DRY_OUTLETS]
        if not stores:
            log.info("zomato partner offers %s: nothing to read%s", label, " (not a read day)" if not full else "")
            continue
        for s in stores:
            try:
                resp = fetch(saved_login["headers"], s["res_id"])
            except PermissionError as e:
                log.error("zomato partner offers %s: %s", label, e)
                ok = False
                break
            except Exception as e:
                log.warning("zomato partner offers %s %s: %s", label, s["res_id"], e)
                ok = False
                continue
            rows = parse(resp)
            if dry:
                print(f"\n{s['brand']} · {s['outlet_name']} ({s['res_id']}): {len(rows)} active campaign(s)")
                for r in rows:
                    print(f"    {r['tag']:18} {r['title']}  → {r['discount_pct']} / cap {r['discount_cap']} / above {r['min_order']}"
                          f" · {r['start_date']}..{r['end_date']}" + ("" if r["discount_pct"] is not None else "   (wording not understood)"))
                if raw:
                    print("    raw texts:", " | ".join(texts(resp))[:4000])
                continue
            with db.transaction() as cur:
                saved += save(cur, s["outlet_id"], rows, datetime.now(timezone.utc))
    log.info("zomato partner offers: %s campaign(s) saved%s", saved, " (dry run: none)" if dry else "")
    return ok
