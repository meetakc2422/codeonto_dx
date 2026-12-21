"""Swiggy: the menus of the outlets picked on the site, checked for damage (core/menus.py does the rest).
Reads the menu the same way the offers check does (swiggy/offers.py)."""

from core import alerts, db
from core import menus as core_menus
from core import offers as core_offers
from core.common import ConfigError, log
from swiggy.offers import config, fetch, spot_from_pin, spot_from_text  # noqa: F401  (run.py asks each job for config)


def shape(data: dict) -> str:
    """What an empty menu reply is made of, with no values from the login: why Swiggy gave no dishes (not delivering here, closed, another layout)."""
    body = data.get("success") or data.get("data") or {}
    cards = body.get("cards") or []
    kinds = sorted({(((c.get("card") or {}).get("card") or {}).get("@type") or ("groupedCard" if c.get("groupedCard") else "?")).rsplit(".", 1)[-1] for c in cards})
    say = lambda v: str(v)[:120]
    return (f"statusCode={data.get('statusCode')} statusMessage={say(data.get('statusMessage'))} top-level={sorted(data)[:8]} "
            f"{len(cards)} cards {kinds[:10]} serviceability={say(body.get('serviceability') or body.get('isServiceable'))}")


def read(headers: dict, t: dict) -> dict:
    data = fetch(headers, t)
    items = core_menus.swiggy_items(data)
    if not items:
        log.warning("swiggy menus %s (%s) at %.4f, %.4f: empty menu reply: %s", t["name"], t["res_id"], t["lat"], t["lng"], shape(data))
    return items


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    headers = (db.load_platform_session("swiggy", "customer_app") or {}).get("headers")
    if not headers:
        raise ConfigError("No Swiggy customer-app login saved: add it on the site's Sessions page (Swiggy · customer app)")
    try:
        find = lambda row: core_offers.locate("swiggy", row, lambda *a: spot_from_pin(headers, *a), lambda q: spot_from_text(headers, q))
        return core_menus.run("swiggy", lambda t: read(headers, t), find)
    except PermissionError as e:
        log.error("swiggy menus: %s", e)
        alerts.incident("Swiggy menus: the customer-app login was refused", f"Menus on Swiggy are not being checked. {e}",
                        "On the site's Sessions page, paste a fresh copied request under Swiggy · customer app.")
        return False
