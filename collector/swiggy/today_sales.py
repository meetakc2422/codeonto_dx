"""Swiggy "today so far" sales per outlet -> sales_snapshots, for the internal 8 pm sales message.

Same partner-dashboard query as business_yesterday.py (`outletWiseMetricDetailsV4`, metric SALES_V2) but with `period: TODAY`; it answers
for midnight to now and says so in its title ("21st December 12:00AM to 05:04PM"), which is checked. One call gives net sales, delivered
orders, net AOV and restaurant-cancelled orders with their loss. Saved in sales_snapshots (one row per outlet and day, overwritten by each
run), never in metric_daily.
"""

import re
import time
from datetime import date, datetime, timedelta, timezone

from core import config as cfg, db, net
from core.common import ConfigError, log

from zomato.business import parse as number

from .business import ORIGIN, config  # noqa: F401  (config: used by run.py --check)
from .business_yesterday import PAGE_SIZE, URL, _title_day

IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
BATCH = cfg.integer("SWIGGY_OUTLET_METRICS_BATCH", 100)


def _fetch(token: str, rids: list[int], day: date, now: datetime) -> tuple[list[dict], object]:
    start = datetime(day.year, day.month, day.day, tzinfo=IST)
    headers = {"Content-Type": "application/json", "Accept": "application/graphql-response+json, application/json",
               "Origin": ORIGIN, "Referer": ORIGIN + "/", "User-Agent": cfg.user_agent(), "access_token": token}
    out, title, page = [], None, 1
    while True:
        query = ("query { outletWiseMetricDetailsV4(input: {rids: %s, period: TODAY, fromDate: %d, toDate: %d, metricId: SALES_V2, "
                 "sort: HIGH_TO_LOW, metricSortField: \"NET_SALES\", pageNumber: %d, pageSize: %d, manageeIds: [\"\"]}) "
                 "{ title showSortFilter outletWiseMetricDetailsV4 { rid metrics } totalCount hasNextPage } }"
                 % ('[' + ','.join(f'"{r}"' for r in rids) + ']', int(start.timestamp() * 1000), int(now.timestamp() * 1000), page, PAGE_SIZE))
        resp = net.post(URL, "swiggy today_sales", headers=headers, json={"query": query, "variables": {}}, timeout=max(cfg.http_timeout(), 45))
        if resp.status_code in (401, 403):
            raise PermissionError("Swiggy session expired; run `run.py swiggy session` for this account")
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("errors"):
            msg = str(payload["errors"][0].get("message", payload["errors"]))
            if "Invalid Session" in msg or "Unauthorized" in msg:
                raise PermissionError("Swiggy session expired; run `run.py swiggy session` for this account")
            raise RuntimeError(f"Swiggy today's sales: {msg[:200]}")
        data = (payload.get("data") or {}).get("outletWiseMetricDetailsV4") or {}
        title = title or data.get("title")
        rows = data.get("outletWiseMetricDetailsV4") or []
        out.extend(rows)
        if not data.get("hasNextPage") or len(out) >= (data.get("totalCount") or 0) or not rows:
            return out, title
        page += 1
        time.sleep(0.5)


def _value(metrics: dict, name: str):
    cell = (metrics or {}).get(name)
    return number(cell.get("value") if isinstance(cell, dict) else cell)


def rows_for(rows: list[dict], by_rid: dict[int, int]) -> list[dict]:
    """One row per mapped outlet Swiggy listed."""
    out = []
    for row in rows:
        try:
            outlet_id = by_rid.get(int(row.get("rid")))
        except (TypeError, ValueError):
            continue
        m = row.get("metrics") or {}
        sales, orders = _value(m, "NET_SALES"), _value(m, "DELIVERED_ORDERS")
        if outlet_id is None or sales is None:
            continue
        orders = int(orders or 0)
        aov = _value(m, "NET_AOV")
        out.append({"outlet_id": outlet_id, "sales": round(sales, 2), "orders": orders,
                    "aov": round(aov if aov is not None else (sales / orders if orders else 0), 2),
                    "cancelled": int(_value(m, "CANCELLED_ORDER") or 0), "cancelled_loss": round(_value(m, "CANCELLED_ORDER_LOSS") or 0, 2)})
    return out


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    try:
        config("")
    except ConfigError as e:
        log.error("swiggy today_sales: %s", e)
        return False
    with db.transaction() as cur:
        accs = {a: db.get_account(cur, "swiggy", a) for a in accounts}
        cur.execute("""SELECT bo.id AS outlet_id, bo.swiggy_id AS res_id FROM brand_outlets bo
                       JOIN swiggy_outlets s ON s.swiggy_id = bo.swiggy_id WHERE bo.is_active AND s.is_active""")
        stores = cfg.keep_stores(cur.fetchall())  # ONLY_RES_IDS
    now = datetime.now(IST)
    day, ok, saved = now.date(), True, 0
    for label, account in accs.items():
        try:
            creds = db.load_credentials(account)
        except ConfigError as e:
            log.error("swiggy today_sales: %s", e)
            return False
        token = creds.get("access_token")
        if not token:
            log.error("swiggy today_sales: account %s has no access_token; run `run.py swiggy session --account %s`", label, label)
            return False
        listed = {str(o.get("rest_id") if isinstance(o, dict) else o) for o in creds.get("outlets") or []}
        mine = [s for s in stores if str(s["res_id"]) in listed]  # only outlets this login can see
        if not mine:
            log.info("swiggy today_sales: account %s has no mapped stores", label)
            continue
        by_rid = {int(s["res_id"]): s["outlet_id"] for s in mine}
        rids = list(by_rid)
        try:
            for i in range(0, len(rids), BATCH):
                rows, title = _fetch(token, rids[i:i + BATCH], day, now)
                answered = _title_day(title, day.year)
                if answered != day:
                    log.warning("swiggy today_sales: Swiggy answered for %s, not %s; skipped", answered, day)
                    ok = False
                    continue
                got = rows_for(rows, by_rid)
                with db.transaction() as cur:
                    for r in got:
                        cur.execute("""INSERT INTO sales_snapshots (outlet_id, platform, day, taken_at, sales, orders, aov, cancelled, cancelled_loss)
                                       VALUES (%s, 'swiggy', %s, %s, %s, %s, %s, %s, %s)
                                       ON CONFLICT (outlet_id, platform, day) DO UPDATE SET taken_at = EXCLUDED.taken_at, sales = EXCLUDED.sales,
                                       orders = EXCLUDED.orders, aov = EXCLUDED.aov, cancelled = EXCLUDED.cancelled, cancelled_loss = EXCLUDED.cancelled_loss""",
                                    (r["outlet_id"], day, now, r["sales"], r["orders"], r["aov"], r["cancelled"], r["cancelled_loss"]))
                saved += len(got)
                time.sleep(1)
            log.info("swiggy today_sales %s %s: %s of %s stores saved", label, day, saved, len(rids))
        except PermissionError as e:
            log.error("swiggy today_sales %s: %s", label, e)
            db.mark_session_expired(account["id"], f"swiggy today_sales: {e}")
            ok = False
        except Exception as e:  # noqa: BLE001
            log.exception("swiggy today_sales %s failed: %s", label, e)
            ok = False
    log.info("swiggy today_sales: %s outlets saved", saved)
    return ok
