"""Swiggy: the offers and coupon codes a customer sees on each of our outlets' restaurant pages (core/offers.py does the rest).

Speaks as the Swiggy customer app, with the headers of the app login saved on the site's Sessions page (Swiggy · customer app),
placed at the outlet's own spot. Shapes mirror apps/competition/swiggy.py."""

import base64
import json
import os

from core import alerts, config as cfg, db
from core.common import ConfigError, log, require_env
from core import offers as core_offers

MENU_URL = "https://disc.swiggy.com/api/v2/menu/{res_id}"
# set per call from the outlet being read, never taken from the saved session
PER_CALL = {"latitude", "longitude", "current-latitude", "current-longitude", "encoded-location-context", "content-length", "host", "x-request-id"}


def config(account: str) -> dict:
    return require_env("SOCIALSPORK_DATABASE_URL")


def parse(resp: dict) -> list[dict]:
    """[{text, code}] from the menu response's header card."""
    import re

    cards = (resp.get("success") or {}).get("cards") or (resp.get("data") or {}).get("cards") or []
    header = next((((c.get("card") or {}).get("card") or {}) for c in cards
                   if ((c.get("card") or {}).get("card") or {}).get("@type", "").endswith("CompactMenuHeader")), {})
    out = []
    for o in (header.get("offers") or {}).get("offers") or []:
        info = o.get("info") or {}
        out.append({"text": " ".join(filter(None, [info.get("header"), info.get("description")])),
                    "code": re.sub(r"^USE\s+", "", info.get("couponCode") or "", flags=re.I)})
    return out


def _context(t: dict) -> str:
    ctx = {"cityId": str(t["city_id"] or ""), "cityName": t["city"] or "", "latLng": {"latitude": t["lat"], "longitude": t["lng"]}, "zoneId": "", "geoZoneIds": None}
    return base64.b64encode(json.dumps(ctx, separators=(",", ":")).encode()).decode()


INDIA = (20.5937, 78.9629)  # where to search from before an outlet has a location


def _get(headers: dict, url: str, lat: float, lng: float, params) -> dict:
    import requests

    h = {**{k: v for k, v in headers.items() if k not in PER_CALL}, "latitude": str(lat), "longitude": str(lng),
         "current-latitude": str(lat), "current-longitude": str(lng),
         "encoded-location-context": _context({"lat": lat, "lng": lng, "city_id": "", "city": ""})}
    with core_offers.paced():
        r = requests.get(url, headers=h, params=params, timeout=30)
    if r.status_code in (401, 403):
        raise PermissionError(f"Swiggy rejected the customer-app login ({r.status_code}): refresh it on the site's Sessions page")
    if r.status_code != 200:
        raise RuntimeError(f"Swiggy answered {r.status_code}")
    return r.json()


def spot_from_pin(headers: dict, lat: float, lng: float, title: str = "", address: str = "") -> dict:
    r = _get(headers, "https://disc.swiggy.com/api/v1/location_based_features", lat, lng, [("lat", lat), ("lng", lng), ("features", "CITY_INFO")])
    info = ((r.get("data") or {}).get("CITY_INFO")) or {}
    city_id = str(info.get("city_id") or "")
    return {"lat": lat, "lng": lng, "city_id": city_id, "city": info.get("city_name", ""), "title": title or info.get("city_name", ""),
            "address": address, "serviceable": bool(city_id)}


def spot_from_text(headers: dict, query: str) -> dict | None:
    """The first match in the app's own address search."""
    lat, lng = INDIA
    r = _get(headers, "https://maps.swiggy.com/place/autocomplete", lat, lng, {"input": query, "location": f"{lat:.4f},{lng:.4f}", "radius": 15000})
    hit = next((p for p in r.get("data") or [] if p.get("place_id")), None)
    if not hit:
        return None
    d = (_get(headers, "https://maps.swiggy.com/address/recommend", lat, lng,
              {"place_id": hit["place_id"], "enrich_poi_components": "true"}).get("data") or [{}])[0]
    loc = (d.get("geometry") or {}).get("location") or {}
    if loc.get("lat") is None:
        return None
    address = d.get("formatted_address", "")
    return spot_from_pin(headers, loc["lat"], loc["lng"], address.split(",")[0], address)


def fetch(headers: dict, t: dict) -> dict:
    import requests

    h = {**{k: v for k, v in headers.items() if k not in PER_CALL}, "latitude": str(t["lat"]), "longitude": str(t["lng"]),
         "current-latitude": str(t["lat"]), "current-longitude": str(t["lng"]), "encoded-location-context": _context(t)}
    body = {"source": "SEARCH", "submitAction": "DEEPLINK", "takeaway": 0, "isSld": 0, "qrEnabled": "false", "request_contexts": []}
    r = requests.post(MENU_URL.format(res_id=t["res_id"]), headers=h, json=body, timeout=30,
                      params={"complete-menu": "true", "lat": t["lat"], "lng": t["lng"]})
    if r.status_code in (401, 403):
        raise PermissionError(f"Swiggy rejected the customer-app login ({r.status_code}): refresh it on the site's Sessions page")
    if r.status_code != 200:
        raise RuntimeError(f"Swiggy answered {r.status_code}")
    try:
        return r.json()
    except ValueError:
        raise RuntimeError("Swiggy sent something that isn't JSON (it may be blocking this machine)")


def show_raw(headers: dict, find) -> bool:
    """--show-raw: read the outlets picked with --res-id and print what the offers part of the reply is made of. Saves and alerts on nothing."""
    import re

    found = core_offers.targets("swiggy", find)
    for reason in core_offers.why_not_read("swiggy", cfg.only_res_ids() - {t["res_id"] for t in found}):
        print("not read ->", reason)
    for t in found:
        resp = fetch(headers, t)
        cards = (resp.get("success") or {}).get("cards") or (resp.get("data") or {}).get("cards") or []
        print(f"\n===== {t['name']} · {t['res_id']}: {len(cards)} cards =====")
        for c in cards:
            card = (c.get("card") or {}).get("card") or {}
            if not card.get("@type", "").endswith("CompactMenuHeader"):
                continue
            offers = card.get("offers")
            print("header fields:", sorted(card))
            print("offers is a", type(offers).__name__, "with fields:", sorted(offers) if isinstance(offers, dict) else "-")
            for k, v in (offers or {}).items() if isinstance(offers, dict) else []:
                if k != "offers":
                    print(f"  {k} = {json.dumps(v, ensure_ascii=False)[:300]}")
            lst = (offers or {}).get("offers") or [] if isinstance(offers, dict) else []
            print("offers in the list:", len(lst))
            for o in lst:
                info = o.get("info") or {}
                print("  -", info.get("couponCode") or "(no code)", "|", info.get("header"), "|", info.get("description"))
            if lst:
                print("one offer's fields:", sorted(lst[0]), "| info fields:", sorted(lst[0].get("info") or {}))
        names = sorted(set(re.findall(r'"([A-Za-z_]*(?:[Oo]ffer|[Cc]oupon|[Ss]eeAll|[Vv]iewAll|[Tt]otal)[A-Za-z_]*)"\s*:', json.dumps(resp))))
        print("fields anywhere in the reply with offer/coupon/total/see-all in the name:", names)
    return True


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    session = db.load_platform_session("swiggy", "customer_app")
    headers = (session or {}).get("headers")
    if not headers:
        raise ConfigError("No Swiggy customer-app login saved: add it on the site's Sessions page (Swiggy · customer app)")
    try:
        find = lambda row: core_offers.locate("swiggy", row, lambda *a: spot_from_pin(headers, *a), lambda q: spot_from_text(headers, q))
        if os.getenv("SHOW_RAW") == "1":
            return show_raw(headers, find)
        return core_offers.run("swiggy", lambda t: parse(fetch(headers, t)), find)
    except PermissionError as e:
        log.error("swiggy offers: %s", e)
        alerts.incident("Swiggy offers: the customer-app login was refused", f"Offers on Swiggy are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Swiggy · customer app.")
        return False
