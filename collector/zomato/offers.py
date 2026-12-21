"""Zomato: the offers and coupon codes a customer sees on each of our outlets' restaurant pages (core/offers.py does the rest).

Asks Zomato's menu API the way menu_proxy.py does (this machine's IP is not a datacenter's, so Zomato answers), with the
token of the app login saved on the site's Sessions page (Zomato · customer app). Parsing mirrors apps/competition/zomato.py."""

import re

import menu_proxy
from core import alerts, db
from core.common import ConfigError, log, require_env
from core import offers as core_offers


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


def parse(resp: dict) -> list[dict]:
    """[{text, code}]: each offer line on the page, with the 'Use code X' line that follows it."""
    out = []
    for t in dict.fromkeys(_texts(resp.get("promo"))):
        if re.match(r"(Flat ₹[\d,]+ OFF above|\d+% OFF up to|Items starting (?:at|@))", t):
            out.append({"text": t, "code": ""})
        elif (m := re.match(r"Use code (\w+)", t)) and out and not out[-1]["code"]:
            out[-1]["code"] = m.group(1)
    return out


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
        return core_offers.run("zomato", read)
    except PermissionError as e:
        log.error("zomato offers: %s", e)
        alerts.incident("Zomato offers: the customer-app login was refused", f"Offers on Zomato are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Zomato · customer app.")
        return False
