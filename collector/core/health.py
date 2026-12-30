"""`run.py alerts health`: once a day, check that every outlet that normally has data still gets it, and email ops the gaps.

An outlet counts as a gap when it had data for a source in the last 14 days but nothing for yesterday: that is a
collector that stopped, an expired login, or an outlet that closed. Outlets that never had data are not nagged about
(that is a setup question, not a failure). Nothing is sent when there are no gaps."""
import html
import os
import time
from datetime import datetime, timedelta, timezone

from . import alerts, config as cfg, db, logins
from .common import log

IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
LOOKBACK_DAYS = 14
# label, table, outlet column, date column, platform column, platforms that should have it
SOURCES = [
    ("Order history", "order_lines", "outlet_id", "order_date", "platform", ("zomato", "swiggy")),
    ("Sales & KPIs", "metric_daily", "outlet_id", "metric_date", "platform", ("zomato", "swiggy")),
    ("Item sales", "item_sales_daily", "outlet_id", "day", "platform", ("zomato",)),
    ("Store uptime", "outlet_uptime_daily", "outlet_id", "day", "platform", ("zomato",)),
]


def find_gaps(cur, yesterday) -> list[dict]:
    since = yesterday - timedelta(days=LOOKBACK_DAYS)
    gaps = []
    for label, table, outlet_col, date_col, plat_col, platforms in SOURCES:
        cur.execute(f"""SELECT t.{outlet_col} AS outlet_id, t.{plat_col} AS platform, max(t.{date_col}) AS last_day,
                               b.name AS brand, bo.outlet_name, bo.area
                        FROM {table} t JOIN brand_outlets bo ON bo.id = t.{outlet_col} JOIN brands b ON b.id = bo.brand_id
                        JOIN clients c ON c.id = b.client_id
                        WHERE bo.is_active AND NOT c.is_demo AND t.{date_col} >= %s AND t.{plat_col} = ANY(%s)
                        GROUP BY t.{outlet_col}, t.{plat_col}, b.name, bo.outlet_name, bo.area""", (since, list(platforms)))
        for r in cur.fetchall():
            if r["last_day"] < yesterday:
                gaps.append({"source": label, "platform": r["platform"], "brand": r["brand"],
                             "outlet": r["area"] or r["outlet_name"], "last_day": r["last_day"]})
    return gaps


PAYOUT_STALE_DAYS = 12  # weekly payouts: an outlet whose newest saved payout ended longer ago than this has stopped being read
PAYOUT_SEEN_DAYS = 60  # ... counted only for outlets that had payouts in this window, so outlets that never have them are not nagged


def payout_gaps(cur, today) -> list[dict]:
    """Payouts the jobs stopped reading, from our own tables (no platform is asked):
    - a mapped outlet that had payouts lately but none ending in the last PAYOUT_STALE_DAYS days (never reached, a run cut
      short, no access any more);
    - a Zomato outlet with payouts in last month (and this month, from the 5th) but no monthly statement saved for it."""
    gaps = []
    for platform, join in (("zomato", "JOIN zomato_outlets m ON m.res_id = bo.zomato_res_id"), ("swiggy", "JOIN swiggy_outlets m ON m.swiggy_id = bo.swiggy_id")):
        cur.execute(f"""SELECT bo.id, b.name AS brand, bo.outlet_name, bo.area, max(pc.end_date) AS last_day
                        FROM payout_cycles pc JOIN brand_outlets bo ON bo.id = pc.outlet_id {join}
                        JOIN brands b ON b.id = bo.brand_id JOIN clients c ON c.id = b.client_id
                        WHERE pc.platform = %s AND bo.is_active AND m.is_active AND NOT c.is_demo AND pc.end_date >= %s
                        GROUP BY bo.id, b.name, bo.outlet_name, bo.area
                        HAVING max(pc.end_date) < %s""", (platform, today - timedelta(days=PAYOUT_SEEN_DAYS), today - timedelta(days=PAYOUT_STALE_DAYS)))
        gaps += [{"source": "Payouts not being read", "platform": platform, "brand": r["brand"], "outlet": r["area"] or r["outlet_name"],
                  "last_day": r["last_day"]} for r in cur.fetchall()]
    first_this = today.replace(day=1)
    months = [((first_this - timedelta(days=1)).replace(day=1), first_this - timedelta(days=1))]
    if today.day >= 5:
        months.append((first_this, today - timedelta(days=1)))
    for first, last in months:
        cur.execute("""SELECT bo.id, b.name AS brand, bo.outlet_name, bo.area
                       FROM brand_outlets bo JOIN zomato_outlets m ON m.res_id = bo.zomato_res_id
                       JOIN brands b ON b.id = bo.brand_id JOIN clients c ON c.id = b.client_id
                       WHERE bo.is_active AND m.is_active AND NOT c.is_demo
                         AND EXISTS (SELECT 1 FROM payout_cycles pc WHERE pc.outlet_id = bo.id AND pc.platform = 'zomato'
                                     AND pc.start_date <= %s AND pc.end_date >= %s)
                         AND NOT EXISTS (SELECT 1 FROM payout_months pm WHERE pm.outlet_id = bo.id AND pm.month = %s AND pm.res_id = bo.zomato_res_id)""",
                    (last, first, first))
        gaps += [{"source": f"Zomato monthly statement not saved ({first:%b %Y})", "platform": "zomato", "brand": r["brand"],
                  "outlet": r["area"] or r["outlet_name"], "last_day": None} for r in cur.fetchall()]
    return gaps


def render(gaps: list[dict], yesterday) -> str:
    """One block per source and platform, brands grouped, worst (longest silent) first."""
    blocks = {}
    for g in gaps:
        blocks.setdefault((g["source"], g["platform"]), []).append(g)
    parts = []
    for (source, platform), rows in sorted(blocks.items(), key=lambda kv: -len(kv[1])):
        by_brand = {}
        for g in rows:
            by_brand.setdefault(g["brand"], []).append(g)
        lines = "".join(
            f'<tr><td style="padding:3px 10px">{html.escape(brand)}</td><td style="padding:3px 10px">{len(items)}</td>'
            f'<td style="padding:3px 10px;color:#667085">{html.escape(", ".join(i["outlet"] for i in items[:4]))}'
            f'{" …" if len(items) > 4 else ""}{_last(items)}</td></tr>'
            for brand, items in sorted(by_brand.items(), key=lambda kv: -len(kv[1])))
        parts.append(f'<h3 style="margin:18px 0 4px">{html.escape(source)} · {html.escape(platform)} · {len(rows)} outlet(s)</h3>'
                     f'<table style="border-collapse:collapse;font-size:13px">{lines}</table>')
    return (f'<div style="font-family:Arial,sans-serif;max-width:900px"><h2 style="color:#c9302c">Data gaps for {yesterday:%d %b}</h2>'
            f'<p>Daily data: these outlets had data in the last {LOOKBACK_DAYS} days but nothing for yesterday. Payouts: outlets whose payouts '
            f'stopped being read, or whose Zomato monthly statement was never saved.</p>{"".join(parts)}'
            f'<p style="color:#667085">Common causes: an expired login (Sessions page), a task that is not running on its server, a run cut short, '
            f'or an outlet that closed. For payouts, run <code>run.py zomato payouts</code> (or swiggy) with ONLY_RES_IDS set to those outlets.</p></div>')


def _last(items: list[dict]) -> str:
    days = [i["last_day"] for i in items if i["last_day"]]
    return f" · last data {min(days):%d %b}" if days else ""


def who_reads_what() -> None:
    """Tell ops about a login whose outlets no server reads, or two do (the Zomato jobs can be split over servers by login)."""
    try:
        with db.transaction() as cur:
            found = logins.problems(cur, datetime.now(timezone.utc))
    except Exception as e:  # noqa: BLE001  the gap check below matters more
        log.warning("health: could not check which server reads which login: %s", e)
        return
    if found:
        log.warning("health: %s", " | ".join(found))
        alerts.incident("Zomato logins and servers don't match", " | ".join(found[:15]),
                        "On each server check the ACCOUNTS line in .env and which tasks are registered: every login needs each job on exactly one server.")


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    yesterday = (datetime.now(IST) - timedelta(days=1)).date()
    with db.transaction() as cur:
        gaps = find_gaps(cur, yesterday) + payout_gaps(cur, yesterday + timedelta(days=1))
    who_reads_what()
    if not gaps:
        log.info("health: no data gaps for %s", yesterday)
        return True
    log.warning("health: %s data gap(s) for %s", len(gaps), yesterday)
    to = [e.strip() for e in os.getenv("ALERT_OPS_EMAILS", "").split(",") if e.strip()]
    if not to:
        log.warning("health: ALERT_OPS_EMAILS is empty, so the gap list was not emailed")
        return True
    return alerts.send_email(to, f"[Codeonto collector] {len(gaps)} data gap(s) for {yesterday:%d %b}", render(gaps, yesterday))
