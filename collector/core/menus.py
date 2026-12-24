"""Menu damage on the outlets picked on the site's Menu page: a dish that loses its photo, description or add-ons, stops showing,
or changes price. Ops are emailed what was lost. Run at 8 am and 8 pm (the "Zomato menu check" and "Swiggy menu check" tasks):

    python run.py all menus

Who made a change (the app, or the owner) can't be seen from the customer app. A loss counts only when two readings show it, as
the apps sometimes answer with a thin page, so outlets where something looks lost are read once more a few minutes later. A dish
has to be missing for a day, as some are shown only at certain hours."""

import html
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone

from . import alerts, db
from . import config as cfg
from . import offers as core_offers
from .common import log

GONE_AFTER = timedelta(hours=23)  # not 24: tomorrow's run at the same hour may start a few minutes sooner
RECHECK_SEC = cfg.integer("MENU_RECHECK_WAIT_SEC", 600)  # how long before reading again an outlet where something looks lost
PERSONAL = ("your orders", "recommended", "most ordered", "order again", "previously", "items starting at", "pair with", "combos for", "your", "top picks")
SWIGGY_CDN = "https://media-assets.swiggy.com/swiggy/image/upload/fl_lossy,f_auto,q_auto,w_600/"
PHOTO_HOSTS = ("zmtcdn.com", "zomato.com", "swiggy.com")
MAILED = {"photo": "Photo removed", "desc": "Description removed", "addon": "Add-ons removed", "gone": "Dish not showing"}


def _item(name, price, photo, desc, addon, offer=None) -> dict:
    """offer: what the dish costs while its own offer runs, or None. Kept for the site's price comparison; a change in it is no damage."""
    return {"name": name or "", "price": price, "photo": photo or "", "desc": (desc or "").strip(), "addon": bool(addon),
            "offer": round(offer, 2) if offer and price and offer < price else None}


def zomato_items(data: dict) -> dict:
    out = {}
    for sec in (data.get("menu") or {}).get("menus") or []:
        sm = sec.get("menu") or {}
        if (sm.get("name") or "").lower().startswith(PERSONAL):
            continue
        for c in sm.get("categories") or []:
            for wrap in (c.get("category") or {}).get("items") or []:
                it = wrap.get("item") or {}
                if it.get("id"):
                    out[str(it["id"])] = _item(it.get("name"), it.get("display_price", it.get("price")), it.get("item_image_url"),
                                               it.get("desc"), it.get("modifier_group_ids"), it.get("discounted_price"))
    return out


def swiggy_items(data: dict) -> dict:
    cards = (data.get("success") or {}).get("cards") or (data.get("data") or {}).get("cards") or []
    regular = next((((c.get("groupedCard") or {}).get("cardGroupMap") or {}).get("REGULAR") or {} for c in cards if c.get("groupedCard")), {})
    out = {}
    for c in regular.get("cards") or []:
        cc = (c.get("card") or {}).get("card") or {}
        if (cc.get("title") or "").lower().startswith(PERSONAL):
            continue
        for block in [cc, *(cc.get("categories") or [])]:
            for ic in block.get("itemCards") or []:
                it = (ic.get("card") or {}).get("info") or {}
                if not it.get("id"):
                    continue
                paise = it.get("price") or it.get("defaultPrice") or it.get("finalPrice")
                desc = re.sub(r"\s*\[Energy:.*?\]", "", it.get("description") or "")
                addon = it.get("addons") or it.get("variants", {}).get("variantGroups") or (it.get("variantsV2") or {}).get("variantGroups")
                out[str(it["id"])] = _item(it.get("name"), round(paise / 100) if paise else None,
                                           SWIGGY_CDN + it["imageId"] if it.get("imageId") else "", desc, addon,
                                           round(it["finalPrice"] / 100) if it.get("finalPrice") else None)
    return out


def _same(name: str) -> str:
    return re.sub(r"\W+", "", name.lower())


def find(now: dict, item_id: str, name: str) -> dict | None:
    """The dish by its id, else by its name: a menu uploaded again can give every dish a new id."""
    return now.get(item_id) or next((v for v in now.values() if _same(v["name"]) == _same(name)), None)


def lost(old: dict, new: dict) -> dict:
    """{kind: (old value, new value)} between two sightings of one dish."""
    out = {}
    if old["photo"] and not new["photo"]:
        out["photo"] = (old["photo"], "")
    if old["desc"] and not new["desc"]:
        out["desc"] = (old["desc"], "")
    if old["addon"] and not new["addon"]:
        out["addon"] = ("yes", "")
    if old["price"] and new["price"] and old["price"] != new["price"]:
        out["price"] = (str(old["price"]), str(new["price"]))
    return out


def compare(base: dict, now: dict, at: datetime) -> tuple[dict, list[dict]]:
    """(the menu to remember, confirmed changes). base is what compare returned last time; a change not yet confirmed keeps the old
    value there, with when and how often it has been seen under "pending"."""
    out, changes, used = {}, [], set()
    for item_id, old in base.items():
        seen = dict(old.get("pending") or {})
        new = find(now, item_id, old["name"])
        if new is None:
            since, n = seen.get("gone") or (at.isoformat(), 0)
            if n >= 1 and at - datetime.fromisoformat(since) >= GONE_AFTER:
                changes.append({"item_id": item_id, "dish": old["name"], "kind": "gone", "old": str(old["price"] or ""), "new": "", "photo_url": old["photo"]})
            else:
                out[item_id] = {**old, "pending": {"gone": [since, n + 1]}}
            continue
        new_id = item_id if item_id in now else next(k for k, v in now.items() if v is new)
        used.add(new_id)
        kept, pending = dict(new), {}
        for kind, (was, is_now) in lost(old, new).items():
            since, n = seen.get(kind) or (at.isoformat(), 0)
            if n >= 1:
                changes.append({"item_id": new_id, "dish": new["name"], "kind": kind, "old": was, "new": is_now, "photo_url": was if kind == "photo" else ""})
            else:
                pending[kind] = [since, 1]
                kept[kind] = old[kind]
        out[new_id] = {**kept, "pending": pending} if pending else kept
    for item_id, new in now.items():
        if item_id not in used and item_id not in out:
            out[item_id] = dict(new)
    return out, changes


def back(change: dict, now: dict) -> bool:
    """Whether the menu has again what an open change says it lost."""
    item = find(now, change["item_id"], change["dish"])
    if item is None:
        return False
    if change["kind"] == "gone":
        return True
    if change["kind"] == "price":
        return str(item["price"]) == change["old"]
    return bool(item[change["kind"]])


def _photo(url: str) -> tuple[bytes | None, str]:
    """A copy of a removed photo, while the app's server still has it."""
    import requests
    from urllib.parse import urlparse

    host = urlparse(url).hostname or ""
    if not url.startswith("https://") or not any(host == h or host.endswith("." + h) for h in PHOTO_HOSTS):
        return None, ""
    try:
        r = requests.get(url, timeout=20)
        kind = r.headers.get("content-type", "").split(";")[0]
        if r.status_code == 200 and kind.startswith("image/") and len(r.content) <= 3_000_000:
            return r.content, kind[:40]
    except requests.RequestException as e:
        log.warning("menu photo %s: %s", url, e)
    return None, ""


def save(platform: str, outlet_id: int, items: dict, at: datetime) -> tuple[list[dict], bool]:
    """Compare one outlet's menu with the remembered one, store both the new memory and the changes. Returns the changes that are
    new, and whether something looks lost but is not yet confirmed."""
    with db.transaction() as cur:
        cur.execute("SELECT id, items FROM outlet_menus WHERE outlet_id = %s AND platform = %s", (outlet_id, platform))
        row = cur.fetchone()
        base = (json.loads(row["items"]) if isinstance(row["items"], str) else row["items"]) if row else {}
        memory, changes = compare(base, items, at) if base else (items, [])
        if row:
            cur.execute("UPDATE outlet_menus SET items = %s, checked_at = %s WHERE id = %s", (json.dumps(memory), at, row["id"]))
        else:
            cur.execute("INSERT INTO outlet_menus (outlet_id, platform, items, checked_at) VALUES (%s, %s, %s, %s)",
                        (outlet_id, platform, json.dumps(memory), at))
        cur.execute("SELECT id, item_id, dish, kind, old FROM menu_changes WHERE outlet_id = %s AND platform = %s AND fixed_at IS NULL",
                    (outlet_id, platform))
        open_now = cur.fetchall()
        for c in open_now:
            if back(c, items):
                cur.execute("UPDATE menu_changes SET fixed_at = %s, closed_how = 'fixed' WHERE id = %s", (at, c["id"]))
    already = {(c["item_id"], c["kind"]) for c in open_now}
    fresh = [c for c in changes if (c["item_id"], c["kind"]) not in already]
    for c in fresh:
        photo, kind = _photo(c["photo_url"]) if c["photo_url"] else (None, "")
        with db.transaction() as cur:
            cur.execute("""INSERT INTO menu_changes (outlet_id, platform, item_id, dish, kind, old, new, photo, photo_type, seen_at, closed_how)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, '')""",
                        (outlet_id, platform, c["item_id"][:80], c["dish"][:300], c["kind"], c["old"], c["new"], photo, kind, at))
    return fresh, any(i.get("pending") for i in memory.values())


def alert(platform: str, found: list[tuple[str, dict]]) -> None:
    """One mail for the whole pass: what was lost, where. Price moves are only shown on the site."""
    found = [(name, c) for name, c in found if c["kind"] in MAILED]
    if not found:
        return
    to = [e.strip() for e in os.getenv("ALERT_OPS_EMAILS", "").split(",") if e.strip()]
    cell = 'style="padding:6px 10px;border:1px solid #d0d7de"'
    rows = "".join(f"<tr><td {cell}>{html.escape(name)}</td><td {cell}>{html.escape(c['dish'])}</td><td {cell}><b>{MAILED[c['kind']]}</b></td></tr>"
                   for name, c in found[:200])
    more = f"<p>and {len(found) - 200} more on the site.</p>" if len(found) > 200 else ""
    page = (f'<div style="font-family:Arial,sans-serif;max-width:900px"><h2>{platform.title()} menus: {len(found)} thing(s) lost</h2>'
            f'<table style="border-collapse:collapse;font-size:13px;width:100%">{rows}</table>{more}'
            f'<p style="color:#57606a">Open Codeonto → Internal → Menu to see them, with copies of removed photos and descriptions.</p></div>')
    alerts.send_email(to, f"[Compass] {platform.title()} menus: {len(found)} thing(s) lost", page)
    alerts.ops_whatsapp("Menu damage", platform.title(), [(c["outlet_id"], f"{name}: {c['dish']} ({MAILED[c['kind']].lower()})") for name, c in found])


def _watched() -> set[int]:
    """The outlets picked on the site's Menu page."""
    with db.transaction() as cur:
        cur.execute("SELECT outlet_id FROM menu_watches")
        return {r["outlet_id"] for r in cur.fetchall()}


def quiet(found: list[tuple[int, str, dict]], notes: set[tuple[int, str]]) -> list[tuple[str, dict]]:
    """(outlet name, change) for the alert mail: without the dishes staff asked not to hear about yet. found = (outlet_id, name, change)."""
    return [(name, c) for outlet_id, name, c in found if (outlet_id, c["dish"][:300]) not in notes]


def _quiet_dishes(platform: str) -> set[tuple[int, str]]:
    """(outlet_id, dish) with a "Don't alert until" date still ahead, by India's calendar."""
    today = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    with db.transaction() as cur:
        cur.execute("SELECT outlet_id, dish FROM menu_notes WHERE platform = %s AND quiet_until > %s", (platform, today))
        return {(r["outlet_id"], r["dish"]) for r in cur.fetchall()}


def run(platform: str, read, find_spot=None) -> bool:
    """One check of the picked outlets on one app. read(target) -> {item_id: dish}; it raises for anything it could not read."""
    watched = _watched()
    todo = [t for t in core_offers.targets(platform, find_spot) if t["outlet_id"] in watched]
    if not todo:
        log.info("%s menus: no restaurant picked on the site's Menu page has a listing here", platform)
        return True
    ok, found, again, done = True, [], [], set()

    def check(t: dict) -> bool:
        nonlocal ok
        try:
            with core_offers.paced():
                items = read(t)
            if not items:  # an empty page says nothing about the menu
                log.warning("%s menus %s (%s): the page came back with no dishes", platform, t["name"], t["res_id"])
                return False
            fresh, unsure = save(platform, t["outlet_id"], items, datetime.now(timezone.utc))
            found.extend((t["outlet_id"], t["name"], {**c, "outlet_id": t["outlet_id"]}) for c in fresh)
            done.add(t["outlet_id"])
            return unsure
        except PermissionError:
            raise
        except Exception as e:  # noqa: BLE001  one outlet failing must not stop the rest
            log.error("%s menus %s (%s): %s", platform, t["name"], t["res_id"], e)
            ok = False
            return False

    for t in todo:
        if check(t):
            again.append(t)
    if again:
        log.info("%s menus: something looks lost at %d outlet(s); reading them again in %d s", platform, len(again), RECHECK_SEC)
        time.sleep(RECHECK_SEC)
        for t in again:
            check(t)
    alert(platform, quiet(found, _quiet_dishes(platform)))
    log.info("%s menus: %d of %d outlet(s) checked, %d new change(s)", platform, len(done), len(todo), len(found))
    return ok
