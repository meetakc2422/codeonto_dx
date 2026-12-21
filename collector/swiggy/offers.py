"""Swiggy: the offers and coupon codes a customer sees on each of our outlets' restaurant pages (core/offers.py does the rest).

Speaks as the Swiggy customer app, with the headers of the app login saved on the site's Sessions page (Swiggy · customer app),
placed at the outlet's own spot. Shapes mirror apps/competition/swiggy.py."""

import base64
import json

from core import alerts, db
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


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    session = db.load_platform_session("swiggy", "customer_app")
    headers = (session or {}).get("headers")
    if not headers:
        raise ConfigError("No Swiggy customer-app login saved: add it on the site's Sessions page (Swiggy · customer app)")
    try:
        return core_offers.run("swiggy", lambda t: parse(fetch(headers, t)))
    except PermissionError as e:
        log.error("swiggy offers: %s", e)
        alerts.incident("Swiggy offers: the customer-app login was refused", f"Offers on Swiggy are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Swiggy · customer app.")
        return False
