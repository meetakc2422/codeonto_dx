"""Swiggy: the coupons a customer can unlock in the cart, found by walking the "add ₹X more to get ..." ladder.

The menu page lists at most 10 offers (often half of them bank offers), so coupons such as FLAT125 or DELULU4FOOD may never show there.
When an item goes into the cart, the app asks disc.swiggy.com/api/v1/layout-section/MENU_ITEM_CART_UPDATE_POP_CROUTON what the cart
unlocks and which coupon is next ("Add ₹349 more to get 'Flat ₹125 Off' with 'FLAT125'"). Asking it again with the cart raised by that
amount gives the next coupon, and so on. Nothing is ordered and no cart is kept by Swiggy: the request only describes a cart.

Uses the Swiggy customer-app login saved on the Sessions page, at the outlet's own spot, with the cheapest item on its menu.
Step 1, this file: print what the ladder finds, save nothing.
    python run.py swiggy cart_offers --dry-run --res-id 20496
"""

import json
import math
import os
import re
import uuid

from core import config as cfg, db
from core import offers as core_offers
from core.common import ConfigError, log, require_env

from .offers import PER_CALL, _context, fetch as fetch_menu, spot_from_pin, spot_from_text

URL = cfg.text("SWIGGY_CART_NUDGE_URL", "https://disc.swiggy.com/api/v1/layout-section/MENU_ITEM_CART_UPDATE_POP_CROUTON")
MAX_STEPS = cfg.integer("SWIGGY_CART_STEPS", 10)       # calls per outlet at most
MAX_TOTAL = cfg.integer("SWIGGY_CART_MAX_TOTAL", 3000)  # never describe a cart above this (₹)


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


# ---- protobuf: the reply is protobuf; only its text is needed, so read every string in it without a schema -------------------------

def _varint(b: bytes, i: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        c = b[i]
        i += 1
        n |= (c & 0x7F) << shift
        shift += 7
        if not c & 0x80:
            return n, i


def strings(b: bytes, depth: int = 0, out: list | None = None) -> list[str]:
    """Every readable text inside a protobuf message, nested ones included, in order."""
    out = [] if out is None else out
    i = 0
    try:
        while i < len(b):
            key, i = _varint(b, i)
            kind = key & 7
            if kind == 0:
                _, i = _varint(b, i)
            elif kind == 1:
                i += 8
            elif kind == 5:
                i += 4
            elif kind == 2:
                size, i = _varint(b, i)
                chunk = b[i:i + size]
                i += size
                if i > len(b):
                    return out
                try:
                    text = chunk.decode("utf-8")
                    if text and all(c.isprintable() or c in "\n\t" for c in text):
                        out.append(text)
                except UnicodeDecodeError:
                    pass
                if depth < 12 and size > 1:
                    strings(chunk, depth + 1, out)
            else:
                return out
    except IndexError:
        pass
    return out


# ---- reading the nudge -------------------------------------------------------------------------------------------------------------

NEXT = re.compile(r"Add\s*₹?\s*([\d,]+(?:\.\d+)?)\s*more to get\s*'([^']+)'", re.I)
CODE = re.compile(r"with\s*'([A-Z0-9]{3,})'", re.I)
UNLOCKED = re.compile(r"'([^']+)'\s*worth\s*₹?\s*([\d,]+)\s*unlocked", re.I)
APPLIED = re.compile(r"'([A-Z0-9]{3,})'\s*unlocked!?", re.I)  # "'FLAT150' unlocked!": a coupon this cart already qualifies for


def read_nudge(texts: list[str]) -> dict:
    """{next: {title, code, more} or None, unlocked: [titles]} from the texts of one reply."""
    joined = "\n".join(re.sub(r"<[^>]+>", "", t) for t in texts)
    nxt = None
    if m := NEXT.search(joined):
        code = CODE.search(joined[m.end():]) or CODE.search(joined)
        nxt = {"title": m.group(2).strip(), "code": code.group(1).upper() if code else "", "more": float(m.group(1).replace(",", ""))}
    unlocked = []
    for m in UNLOCKED.finditer(joined):
        if m.group(1).strip() not in unlocked:
            unlocked.append(m.group(1).strip())
    applied = []
    for m in APPLIED.finditer(joined):
        if m.group(1).upper() not in applied:
            applied.append(m.group(1).upper())
    return {"next": nxt, "unlocked": unlocked, "applied": applied}


# ---- the menu: an item to put in the described cart ------------------------------------------------------------------------------

def cheapest_item(menu: dict) -> dict | None:
    """{id, price} of the cheapest item in stock on the menu reply (prices there are in paise)."""
    best = None

    def walk(o):
        nonlocal best
        if isinstance(o, dict):
            info = o.get("info") if isinstance(o.get("info"), dict) else None
            if info and info.get("id") and (info.get("price") or info.get("defaultPrice")) and info.get("inStock", 1) not in (0, False):
                rupees = (info.get("price") or info.get("defaultPrice")) / 100
                if rupees >= 100 and (best is None or rupees < best["price"]):
                    best = {"id": str(info["id"]), "price": rupees, "name": info.get("name", "")}
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(menu)
    return best  # items under ₹100 are left out: they are often the freebie itself, and small carts get a "small order" nudge


def zone_of(menu: dict) -> str:
    m = re.search(r'"zone_?[iI]d"\s*:\s*"?(\d+)', json.dumps(menu))
    return m.group(1) if m else ""


# ---- one described cart --------------------------------------------------------------------------------------------------------------

def _money(v: float) -> dict:
    return {"currency": "CURRENCY_CODE_INR", "value": float(v)}


def body(res_id: str, item: dict, count: int, zone: str) -> dict:
    total = round(item["price"] * count, 2)
    return {"cartTotal": _money(total),
            "menuItemCartUpdateRequest": {
                "frequency_ctx": {"frequency_info": [{"threshold_breached": "false", "type": "FREQUENCY_TYPE_EGREGIOUS"}]},
                "menu_progress_bar": {
                    "items_ctx": {"items": [{"count": count, "default_variant_price": _money(item["price"]), "item_id": item["id"],
                                             "orderable_item_id": item["id"], "price": _money(item["price"]), "variant_price": _money(item["price"])}]},
                    "nudge_offers_meta": "", "page_type": "menu",
                    "request_ctx": {"channel": "CHANNEL_SWIGGY", "marketplace_id": "1", "marketplace_business_line": "BUSINESS_LINE_REGULAR",
                                    "marketplace_category": "CATEGORY_FOOD", "request_id": str(uuid.uuid4())},
                    "zone_id": zone}},
            "restaurant_id": str(res_id)}


def ask(headers: dict, t: dict, item: dict, count: int, zone: str) -> list[str]:
    import requests

    h = {**{k: v for k, v in headers.items() if k not in PER_CALL}, "latitude": str(t["lat"]), "longitude": str(t["lng"]),
         "current-latitude": str(t["lat"]), "current-longitude": str(t["lng"]), "encoded-location-context": _context(t),
         "accept": "application/x-protobuf", "content-type": "application/json; charset=utf-8"}
    with core_offers.paced():
        r = requests.post(URL, headers=h, params={"lat": t["lat"], "lng": t["lng"]}, json=body(t["res_id"], item, count, zone), timeout=30)
    if r.status_code in (401, 403):
        raise PermissionError(f"Swiggy rejected the customer-app login ({r.status_code}): refresh it on the site's Sessions page")
    if r.status_code != 200:
        raise RuntimeError(f"Swiggy answered {r.status_code}: {r.text[:200]}")
    return strings(r.content)


STEPS = [int(x) for x in cfg.text("SWIGGY_CART_TOTALS", "199,349,499,599,749,999,1499,1999").split(",") if x.strip().isdigit()]


def _readable(texts: list[str]) -> list[str]:
    """The texts a person would read (ids, tokens and file names left out), for --show-raw."""
    return [x for x in texts if " " in x.strip() and len(x) < 300]


def ladder(headers: dict, t: dict, show=print) -> list[dict]:
    """Describe carts of rising value (SWIGGY_CART_TOTALS, plus each "add ₹X more" the answers point to) and collect every coupon the
    answers name as next to unlock. A small cart gets a "small order" nudge instead of a coupon, so a single small cart is not enough.
    [{code, title, min_order}]."""
    menu = fetch_menu(headers, t)
    item, zone = cheapest_item(menu), zone_of(menu)
    if not item:
        show("  no priced item found on the menu; skipped")
        return []
    show(f"  item {item['id']} ({item['name'][:40]}) at ₹{item['price']:g}; zone {zone or 'unknown'}")
    found, seen, asked = [], set(), set()
    queue = [math.ceil(x / item["price"]) for x in STEPS if x <= MAX_TOTAL]
    calls = 0
    while queue and calls < MAX_STEPS:
        count = queue.pop(0)
        if count in asked or count < 1 or item["price"] * count > MAX_TOTAL:
            continue
        asked.add(count)
        calls += 1
        total = item["price"] * count
        texts = ask(headers, t, item, count, zone)
        got = read_nudge(texts)
        show(f"  cart ₹{total:g}: qualifies for {got['applied'] or '-'}; unlocked {got['unlocked'] or '-'}; next {got['next'] or 'none'}")
        for code in got["applied"]:  # e.g. FLAT150, never named as "next" because a bigger step was nearer
            if code not in seen:
                seen.add(code)
                found.append({"code": code, "title": "", "min_order": None, "qualifies_at": round(total)})
        if os.getenv("SHOW_RAW") == "1":
            show("    texts: " + " | ".join(_readable(texts)))
        nxt = got["next"]
        if nxt and (nxt["code"] or nxt["title"]) not in seen:
            seen.add(nxt["code"] or nxt["title"])
            found.append({"code": nxt["code"], "title": nxt["title"], "min_order": round(total + nxt["more"])})
            beyond = math.ceil((total + nxt["more"]) / item["price"])
            if beyond not in asked:  # the cart that unlocks it shows what comes after it
                queue.insert(0, beyond)
    return found


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    require_env("SOCIALSPORK_DATABASE_URL")
    if os.getenv("SWIGGY_T1_DRY_RUN", "").strip() != "1":
        log.error("swiggy cart offers: only --dry-run exists so far (it prints what the cart ladder finds); nothing is saved yet")
        return False
    if not os.getenv("ONLY_RES_IDS"):
        log.error("swiggy cart offers: give one or a few outlets with --res-id for the dry run")
        return False
    session = db.load_platform_session("swiggy", "customer_app")
    headers = (session or {}).get("headers")
    if not headers:
        raise ConfigError("No Swiggy customer-app login saved: add it on the site's Sessions page (Swiggy · customer app)")
    find = lambda row: core_offers.locate("swiggy", row, lambda *a: spot_from_pin(headers, *a), lambda q: spot_from_text(headers, q))
    for t in core_offers.targets("swiggy", find):
        print(f"\n===== {t['name']} · {t['res_id']} =====")
        try:
            found = ladder(headers, t)
        except PermissionError as e:
            log.error("swiggy cart offers: %s", e)
            return False
        except Exception as e:
            log.warning("swiggy cart offers %s: %s", t["res_id"], e)
            continue
        print(f"  coupons found in the cart: {len(found)}")
        for f in found:
            print(f"    {f['code'] or '(no code)':16} {f['title']}  · " + (f"from ₹{f['min_order']}" if f["min_order"] else f"applies at ₹{f['qualifies_at']}"))
    return True
