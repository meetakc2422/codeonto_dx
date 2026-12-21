"""Zomato: the menus of the outlets picked on the site, checked for damage (core/menus.py does the rest).
Reads the menu the same way the offers check does (zomato/offers.py)."""

import menu_proxy
from core import alerts, db
from core import menus as core_menus
from core import offers as core_offers
from core.common import ConfigError, log
from zomato.offers import config, spot_from_pin, spot_from_text  # noqa: F401  (run.py asks each job for config)


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    headers = ((db.load_platform_session("zomato", "customer_app") or {}).get("headers")) or {}
    token = headers.get("x-zomato-access-token") or headers.get("x-access-token") or ""
    if not token:
        raise ConfigError("No Zomato customer-app login saved: add it on the site's Sessions page (Zomato · customer app)")

    def read(t: dict) -> dict:
        status, data = menu_proxy.fetch_menu(int(t["res_id"]), t["lat"], t["lng"], str(t["city_id"] or "1"), token)
        if status in (401, 403):
            raise PermissionError(f"Zomato refused the customer-app login ({status}): refresh it on the site's Sessions page")
        if status != 200 or not data:
            raise RuntimeError(f"Zomato answered {status}")
        return core_menus.zomato_items(data)

    try:
        find = lambda row: core_offers.locate("zomato", row, lambda *a: spot_from_pin(headers, *a), lambda q: spot_from_text(headers, q))
        return core_menus.run("zomato", read, find)
    except PermissionError as e:
        log.error("zomato menus: %s", e)
        alerts.incident("Zomato menus: the customer-app login was refused", f"Menus on Zomato are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Zomato · customer app.")
        return False
