"""Zomato: the offers and coupon codes a customer sees on each of our outlets' restaurant pages (core/offers.py does the rest).

Asks Zomato's menu API the way menu_proxy.py does (this machine's IP is not a datacenter's, so Zomato answers), with the
token of the app login saved on the site's Sessions page (Zomato · customer app). Parsing mirrors apps/competition/zomato.py."""

import os
import re
import uuid

import menu_proxy
from core import alerts, config as cfg, db
from core.common import ConfigError, log, require_env
from core import offers as core_offers


API = "https://api.zomato.com/gw"
INDIA = (20.5937, 78.9629)  # where to search from before an outlet has a location
# set per call, never taken from the saved session
PER_CALL = {"x-request-id", "x-present-lat", "x-present-long", "x-user-defined-lat", "x-user-defined-long",
            "x-present-horizontal-accuracy", "x-city-id", "x-o2-city-id", "x-location-token", "content-length", "host"}


def _post(headers: dict, path: str, body: dict, lat: float, lng: float) -> dict:
    import requests

    h = {**{k: v for k, v in headers.items() if k.lower() not in PER_CALL}, "x-request-id": str(uuid.uuid4()),
         "content-type": "application/json; charset=UTF-8", "x-present-lat": str(lat), "x-present-long": str(lng),
         "x-user-defined-lat": str(lat), "x-user-defined-long": str(lng), "x-present-horizontal-accuracy": "15"}
    with core_offers.paced():
        r = requests.post(f"{API}/{path}", headers=h, json=body, timeout=30)
    if r.status_code in (401, 403):
        raise PermissionError(f"Zomato refused the customer-app login ({r.status_code}): refresh it on the site's Sessions page")
    if r.status_code != 200:
        raise RuntimeError(f"Zomato answered {r.status_code}")
    return r.json()


def _details(headers: dict, raw: dict, lat: float, lng: float) -> dict:
    """Confirm a location as the app does on tap: what later calls are placed with."""
    resp = _post(headers, "user/location/details", {"location": raw, "source": "delivery_home", "lang": "en"}, lat, lng)
    loc = (resp.get("response") or {}).get("location") or {}
    place = loc.get("place") or {}
    return {"lat": loc.get("entity_latitude", lat), "lng": loc.get("entity_longitude", lng), "city_id": loc.get("city_id"),
            "entity_id": loc.get("entity_id"), "entity_type": loc.get("entity_type"), "poi_id": loc.get("current_poi_id"),
            "delivery_subzone_id": place.get("delivery_subzone_id"), "serviceable": place.get("o2_serviceablity"),
            "cell_id": place.get("cell_id"), "place_type": place.get("place_type", "DSZ"), "title": loc.get("entity_title", ""),
            "address": loc.get("entity_subtitle", "")}


def spot_from_pin(headers: dict, lat: float, lng: float, title: str = "", address: str = "") -> dict:
    raw = {"entity_latitude": lat, "entity_longitude": lng, "user_defined_latitude": lat, "user_defined_longitude": lng,
           "entity_id": 0, "entity_type": "", "location_type": "geocode", "entity_title": "", "entity_subtitle": "", "place": {}}
    return _details(headers, raw, lat, lng)


def spot_from_text(headers: dict, query: str) -> dict | None:
    """The first match in the app's own location search."""
    lat, lng = INDIA
    body = {"search_text": query, "source": "delivery_home", "lang": "en", "postback_params": "{}", "recent_locations": [],
            "device_location": {"latitude": lat, "longitude": lng, "accuracy": 15},
            "location_permissions": {"device_location_on": True, "location_permission_available": True, "precise_location_permission_available": True}}
    for item in (_post(headers, "user/location/search", body, lat, lng).get("response") or {}).get("results", []):
        kind = (item.get("layout_config") or {}).get("snippet_type") or ""
        raw = (((item.get(kind) or {}).get("click_action") or {}).get("update_location_result") or {}).get("location")
        if kind.startswith("location_text") and raw and raw.get("entity_latitude") is not None:
            d = _details(headers, raw, raw["entity_latitude"], raw["entity_longitude"])
            return {**d, "title": d["title"] or raw.get("entity_title", ""), "address": d["address"] or raw.get("entity_subtitle", "")}
    return None


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


def _texts(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "text" and isinstance(v, str):
                yield v
            else:
                yield from _texts(v)
    elif isinstance(o, list):
        for v in o:
            yield from _texts(v)


# Other offer lines the page shows, seen in a real reply: "Items at 50% off", "Items @ 50% OFF", "Free delivery above ₹99". Not kept:
# the bare "Free Delivery" and "50% OFF" labels, "Gold exclusive" lines and "Special Price", which are headings and badges.
MORE = re.compile(r"(Items\s*(?:at|@)\s*\d+%\s*off|Free delivery above ₹[\d,]+|Flat\s*\d+%\s*off|\d+%\s*off\s+above\s*₹)", re.I)


def parse(resp: dict) -> list[dict]:
    """[{text, code}]: each offer line on the page, with the 'Use code X' line that follows it."""
    out = []
    for t in dict.fromkeys(_texts(resp.get("promo"))):
        if re.match(r"(Flat ₹[\d,]+ OFF above|\d+% OFF up to|Items starting (?:at|@))", t) or MORE.match(t):
            out.append({"text": t, "code": ""})
        elif (m := re.match(r"Use code (\w+)", t)) and out and not out[-1]["code"]:
            out[-1]["code"] = m.group(1)
    return out


def show_raw(token: str, find) -> bool:
    """--show-raw: read the outlets picked with --res-id and print what the reply holds about offers, and what parse() makes of it.
    Saves and alerts on nothing."""
    found = core_offers.targets("zomato", find)
    for reason in core_offers.why_not_read("zomato", cfg.only_res_ids() - {t["res_id"] for t in found}):
        print("not read ->", reason)
    for t in found:
        status, data = menu_proxy.fetch_menu(int(t["res_id"]), t["lat"], t["lng"], str(t["city_id"] or "1"), token)
        print(f"\n===== {t['name']} · {t['res_id']}: HTTP {status} =====")
        if not isinstance(data, dict):
            print("no JSON reply:", str(data)[:200])
            continue
        print("top-level fields:", sorted(data))
        promo = data.get("promo")
        print("promo:", "missing" if promo is None else f"{type(promo).__name__}, fields {sorted(promo) if isinstance(promo, dict) else len(promo)}")
        lines = list(dict.fromkeys(_texts(promo)))
        print(f"every text inside promo ({len(lines)}):")
        for x in lines:
            print("  -", x[:140])
        others = [x for x in dict.fromkeys(_texts({k: v for k, v in data.items() if k != "promo"}))
                  if re.search(r"(?i)\boff\b|offer|coupon|use code|% ?off|free delivery|cashback", x)]
        print(f"offer-looking texts elsewhere in the reply ({len(others)}):")
        for x in others[:40]:
            print("  -", x[:140])
        kept = parse(data)
        print(f"parse() keeps {len(kept)}:", [f"{o['code'] or '(no code)'}: {o['text']}" for o in kept])
    return True


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    headers = ((db.load_platform_session("zomato", "customer_app") or {}).get("headers")) or {}
    token = headers.get("x-zomato-access-token") or headers.get("x-access-token") or ""
    if not token:
        raise ConfigError("No Zomato customer-app login saved: add it on the site's Sessions page (Zomato · customer app)")

    def read(t: dict) -> list[dict]:
        status, data = menu_proxy.fetch_menu(int(t["res_id"]), t["lat"], t["lng"], str(t["city_id"] or "1"), token)
        if status in (401, 403):
            raise PermissionError(f"Zomato refused the customer-app login ({status}): refresh it on the site's Sessions page")
        if status != 200 or not data:
            raise RuntimeError(f"Zomato answered {status}")
        return parse(data)

    try:
        find = lambda row: core_offers.locate("zomato", row, lambda *a: spot_from_pin(headers, *a), lambda q: spot_from_text(headers, q))
        if os.getenv("SHOW_RAW") == "1":
            return show_raw(token, find)
        return core_offers.run("zomato", read, find)
    except PermissionError as e:
        log.error("zomato offers: %s", e)
        alerts.incident("Zomato offers: the customer-app login was refused", f"Offers on Zomato are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Zomato · customer app.")
        return False
