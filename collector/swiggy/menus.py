"""Swiggy: the menus of the outlets picked on the site, checked for damage (core/menus.py does the rest).
Reads the menu the same way the offers check does (swiggy/offers.py)."""

from core import alerts, db
from core import menus as core_menus
from core import offers as core_offers
from core.common import ConfigError, log
from swiggy.offers import config, fetch, spot_from_pin, spot_from_text  # noqa: F401  (run.py asks each job for config)


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    headers = (db.load_platform_session("swiggy", "customer_app") or {}).get("headers")
    if not headers:
        raise ConfigError("No Swiggy customer-app login saved: add it on the site's Sessions page (Swiggy · customer app)")
    try:
        find = lambda row: core_offers.locate("swiggy", row, lambda *a: spot_from_pin(headers, *a), lambda q: spot_from_text(headers, q))
        return core_menus.run("swiggy", lambda t: core_menus.swiggy_items(fetch(headers, t)), find)
    except PermissionError as e:
        log.error("swiggy menus: %s", e)
        alerts.incident("Swiggy menus: the customer-app login was refused", f"Menus on Swiggy are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Swiggy · customer app.")
        return False
