"""Zomato "today so far" sales per outlet -> sales_snapshots, for the internal 8 pm sales message.

The owner-hub report (`multi-outlet-breakdown?selected_tab=tab_daily&filter=...&selected_date=TODAY`) lists every outlet the login
can see with one figure for the day so far. Four calls: total_sales (before discounts), delivered_orders, average_order_value and
rejected_orders (a share, e.g. "28.6%"). Saved per outlet in sales_snapshots (one row per outlet and day, overwritten by each run),
never in metric_daily, which holds the final figures.
"""

import re
import time
from datetime import datetime, timedelta, timezone

from core import alerts, config as cfg, db, logins, retry
from core.common import ConfigError, log, require_env

from .business import parse as number  # '₹38,393' -> 38393.0, '28.6%' -> 28.6
from .offline_hours import ID, RateLimited, URL, _text
from .outlets import _cookies
from .reviews import _headers

IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
FILTERS = ("total_sales", "delivered_orders", "average_order_value", "rejected_orders")


def config(account: str) -> dict:
    return require_env("CODEONTO_DATABASE_URL")


def parse(body: dict) -> dict[str, float]:
    """{res_id: the figure shown} from one report's rows ("Outlet name, ID: 12345" with the value as its subtitle)."""
    out = {}
    for block in body.get("results") or []:
        for item in (block.get("multi_line_text_snippet_type_2") or {}).get("items") or []:
            m = ID.search(_text(item.get("title")))
            n = number(_text(item.get("subtitle")).strip())
            if m and n is not None:
                out[m.group(1)] = n
    return out


def _fetch(cookies: dict, day, name: str) -> dict[str, float]:
    import requests

    resp = requests.get(URL, params={"selected_tab": "tab_daily", "filter": name, "selected_date": day.isoformat()},
                        headers={**_headers(cookies), "user-agent": cfg.user_agent()}, cookies=cookies, timeout=cfg.http_timeout())
    if resp.status_code in (401, 403):
        raise PermissionError("Zomato session expired; run `run.py zomato session` for this account")
    if resp.status_code == 429:
        raise RateLimited("Zomato rate limit (429) on the owner-hub report")
    resp.raise_for_status()
    return parse(resp.json())


def rows_for(figures: dict[str, dict[str, float]], by_res: dict[str, int]) -> list[dict]:
    """One row per mapped outlet the report listed: sales, orders, average order value, rejection share."""
    out = []
    for res_id, sales in figures["total_sales"].items():
        if res_id not in by_res:
            continue
        orders = int(figures["delivered_orders"].get(res_id, 0))
        aov = figures["average_order_value"].get(res_id)
        out.append({"outlet_id": by_res[res_id], "sales": round(sales, 2), "orders": orders,
                    "aov": round(aov if aov is not None else (sales / orders if orders else 0), 2) if (aov or orders) else None,
                    "rejection_pct": figures["rejected_orders"].get(res_id)})
    return out


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("zomato today_sales: %s", e)
        return False
    with db.transaction() as cur:
        accs = {a: db.get_account(cur, "zomato", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, z.account_id FROM brand_outlets bo
                       JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id WHERE bo.is_active AND z.is_active""")
        by_res = {str(r["res_id"]): r["outlet_id"] for r in logins.keep_mine(cur, "zomato", accs.values(), cur.fetchall(), "zomato today_sales")}
    if not by_res:
        log.info("zomato today_sales: no Zomato ids are mapped to stores yet")
        return True
    now = datetime.now(IST)
    day, ok, saved = now.date(), True, 0
    for name, account in accs.items():
        try:
            cookies = _cookies(db.load_credentials(account))
            figures = {}
            for f in FILTERS:
                figures[f] = retry.call(lambda f=f: _fetch(cookies, day, f), f"zomato today_sales {name} {f}", slow=(RateLimited,))
                time.sleep(__import__("random").uniform(*cfg.numbers("TODAY_SALES_PACE_SEC", "1,2")))
            rows = rows_for(figures, by_res)
            with db.transaction() as cur:
                for r in rows:
                    cur.execute("""INSERT INTO sales_snapshots (outlet_id, platform, day, taken_at, sales, orders, aov, rejection_pct)
                                   VALUES (%s, 'zomato', %s, %s, %s, %s, %s, %s)
                                   ON CONFLICT (outlet_id, platform, day) DO UPDATE SET taken_at = EXCLUDED.taken_at, sales = EXCLUDED.sales,
                                   orders = EXCLUDED.orders, aov = EXCLUDED.aov, rejection_pct = EXCLUDED.rejection_pct""",
                                (r["outlet_id"], day, now, r["sales"], r["orders"], r["aov"], r["rejection_pct"]))
            saved += len(rows)
            log.info("zomato today_sales %s %s: %s of our outlets saved (%s listed)", name, day, len(rows), len(figures["total_sales"]))
        except PermissionError as e:
            log.error("zomato today_sales %s: %s", name, e)
            db.mark_session_expired(account["id"], f"zomato today_sales: {e}")
            alerts.incident(f"Zomato session expired: {name}", str(e), f"Use Log in again on the Sessions page, or run `python run.py zomato session --account {name}`.")
            ok = False
        except Exception as e:  # noqa: BLE001
            log.exception("zomato today_sales %s failed: %s", name, e)
            ok = False
    log.info("zomato today_sales: %s outlets saved", saved)
    return ok
