"""`run.py alerts odd`: email ops when saved numbers look wrong, before they reach a client report.

Three checks, on our own tables (no platform is asked):
  1. Payouts that don't add up: a paid, checked payout whose statement and orders disagree (or an order's fee or payout
     doesn't add up, the order count is off, paid without a UTR...), and payouts past their date still not paid.
  2. Sales or orders far off an outlet's normal: a day in the last few that is more than ODD_HIGH_X times or less than
     ODD_LOW_X times the outlet's median of the 4 weeks before; a negative figure; orders without sales or sales without orders.
  3. Two outlets with the very same sales and orders on the same day and app: the sign of one store's numbers saved
     under another (a wrong mapping, or a login that answered with another store's figures).
Runs a few times a day, after the data jobs. Each finding is emailed once (logs/odd_data_seen.json remembers them), so
the same payout or day is not repeated; nothing is sent when there is nothing new.
"""

import html
import json
import os
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from . import alerts, config as cfg, db
from .common import PROJECT_DIR, log

IST = timezone(timedelta(minutes=cfg.timezone_offset_minutes()))
SEEN_FILE = PROJECT_DIR / "logs" / "odd_data_seen.json"
SEEN_DAYS = 45
RECENT_DAYS = 3  # days that are checked (data for a day keeps arriving for a while)
BASE_DAYS = 28  # the outlet's normal: the median of these days before
MIN_BASE_DAYS = 10  # fewer days of history than this: no normal yet, not checked
HIGH_X = cfg.numbers("ODD_HIGH_X", "4")[0]
LOW_X = cfg.numbers("ODD_LOW_X", "0.2")[0]
MIN_NORMAL_SALES = cfg.numbers("ODD_MIN_NORMAL_SALES", "3000")[0]  # outlets that normally sell less are too noisy to judge
SAME_MIN_ORDERS = 5  # identical figures below this many orders can be chance
PAYOUT_DAYS = 45
OVERDUE_GRACE_DAYS = 1  # statuses are read at 12:00 and 18:00: a payout due yesterday may simply not be read as paid yet
ROWS_PER_KIND = 40  # the email lists this many per check, then "and N more"
SALES = {"zomato": "gross_revenue", "swiggy": "net_revenue"}
ISSUE_LABELS = {
    "payout_mismatch": "payout doesn't match its orders",
    "order_count_mismatch": "order count doesn't match the report",
    "unsettled_orders": "paid, but orders are still unsettled",
    "order_payout_math": "an order's payout doesn't add up",
    "order_fee_math": "an order's service fee doesn't add up",
    "fee_rate_changed": "base service fee % differs between orders",
    "paid_without_utr": "paid, but has no UTR",
    "unknown_statement_section": "a statement section we don't recognise",
    "overdue": "payout date has passed, not paid yet",
}
OUTLETS = """JOIN brand_outlets bo ON bo.id = {t}.outlet_id JOIN brands b ON b.id = bo.brand_id JOIN clients c ON c.id = b.client_id"""
LIVE = "bo.is_active AND NOT c.is_demo"


def _name(r) -> str:
    return f"{r['brand']} · {r['area'] or r['outlet_name']}"


def payout_findings(cur, today) -> list[dict]:
    cur.execute(f"""SELECT pc.platform, pc.outlet_id, pc.start_date, pc.end_date, pc.status, pc.payout_date, pc.net_payout, pc.expected_payout,
                           pc.discrepancy, pc.issues, b.name AS brand, bo.outlet_name, bo.area
                    FROM payout_cycles pc {OUTLETS.format(t="pc")}
                    WHERE {LIVE} AND pc.end_date >= %s
                      AND ((pc.reconciled_at IS NOT NULL AND pc.issues::text <> '[]')
                           OR (upper(pc.status) = 'TO BE PAID' AND pc.payout_date < %s))""", (today - timedelta(days=PAYOUT_DAYS), today - timedelta(days=OVERDUE_GRACE_DAYS)))
    out = []
    for r in cur.fetchall():
        issues = list(r["issues"] or [])
        # a ₹0 payout whose orders less deductions come to less than nothing is carried into the next one: not a mismatch
        if "payout_mismatch" in issues and not r["net_payout"] and r["expected_payout"] is not None and r["expected_payout"] < 0:
            issues.remove("payout_mismatch")
        if (r["status"] or "").upper() == "TO BE PAID" and r["payout_date"] and r["payout_date"] < today - timedelta(days=OVERDUE_GRACE_DAYS):
            issues.append("overdue")
        if not issues:
            continue
        diff = f" (off by ₹{abs(r['discrepancy']):,.2f})" if "payout_mismatch" in issues and r["discrepancy"] is not None else ""
        out.append({"key": f"pay:{r['platform']}:{r['outlet_id']}:{r['start_date']}:{r['end_date']}:{','.join(sorted(issues))}",
                    "kind": "Payouts that don't add up", "platform": r["platform"], "outlet": _name(r),
                    "what": f"{r['start_date']:%d %b} to {r['end_date']:%d %b}: " + "; ".join(ISSUE_LABELS.get(i, i) for i in issues) + diff})
    return out


def _daily(cur, since) -> dict:
    """(platform, outlet) -> {day: {"sales", "orders"}} for live outlets, plus the outlets' names."""
    codes = list(SALES.values()) + ["delivered_orders"]
    cur.execute(f"""SELECT m.platform, m.outlet_id, m.metric_date AS day, k.code, m.value, b.name AS brand, bo.outlet_name, bo.area
                    FROM metric_daily m JOIN kpis k ON k.id = m.kpi_id {OUTLETS.format(t="m")}
                    WHERE {LIVE} AND m.metric_date >= %s AND k.code = ANY(%s) AND m.platform = ANY(%s)""", (since, codes, list(SALES)))
    data, names = defaultdict(lambda: defaultdict(dict)), {}
    for r in cur.fetchall():
        if r["code"] != "delivered_orders" and r["code"] != SALES.get(r["platform"]):
            continue
        field = "orders" if r["code"] == "delivered_orders" else "sales"
        data[(r["platform"], r["outlet_id"])][r["day"]][field] = float(r["value"]) if r["value"] is not None else None
        names[r["outlet_id"]] = _name(r)
    return data, names


def sales_findings(data, names, today) -> list[dict]:
    recent = [today - timedelta(days=i) for i in range(1, RECENT_DAYS + 1)]
    out = []
    for (platform, oid), days in data.items():
        base = [d["sales"] for day, d in days.items() if day < recent[-1] and d.get("sales") and d["sales"] > 0]
        normal = statistics.median(base) if len(base) >= MIN_BASE_DAYS else None
        for day in recent:
            d = days.get(day)
            if not d:
                continue  # no data for the day: the data-gap email covers that
            sales, orders = d.get("sales"), d.get("orders")
            why = None
            if (sales is not None and sales < 0) or (orders is not None and orders < 0):
                why = f"a negative figure (sales {sales}, orders {orders})"
            elif orders and orders > 0 and sales == 0:
                why = f"{orders:.0f} orders but no sales"
            elif sales and sales > 0 and orders == 0:
                why = f"sales ₹{sales:,.0f} but no orders"
            elif normal and normal >= MIN_NORMAL_SALES and sales is not None and sales > 0:
                if sales > normal * HIGH_X:
                    why = f"sales ₹{sales:,.0f}, {sales / normal:.1f}× its usual ₹{normal:,.0f}"
                elif sales < normal * LOW_X:
                    why = f"sales ₹{sales:,.0f}, only {sales / normal * 100:.0f}% of its usual ₹{normal:,.0f}"
            if why:
                out.append({"key": f"sales:{platform}:{oid}:{day}", "kind": "Sales far off the outlet's normal", "platform": platform,
                            "outlet": names[oid], "what": f"{day:%d %b}: {why}"})
    return out


def same_findings(data, names, today) -> list[dict]:
    recent = {today - timedelta(days=i) for i in range(1, RECENT_DAYS + 1)}
    groups = defaultdict(list)
    for (platform, oid), days in data.items():
        for day, d in days.items():
            if day in recent and d.get("orders") and d["orders"] >= SAME_MIN_ORDERS and d.get("sales"):
                groups[(platform, day, d["sales"], d["orders"])].append(oid)
    out = []
    for (platform, day, sales, orders), oids in groups.items():
        if len(oids) > 1:
            oids = sorted(oids)
            out.append({"key": f"same:{platform}:{day}:{','.join(map(str, oids))}", "kind": "Outlets with identical figures", "platform": platform,
                        "outlet": " = ".join(names[o] for o in oids),
                        "what": f"{day:%d %b}: the same sales ₹{sales:,.2f} and {orders:.0f} orders (one store's numbers saved under another?)"})
    return out


def _load_seen(today) -> dict:
    try:
        seen = json.loads(SEEN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    cutoff = str(today - timedelta(days=SEEN_DAYS))
    return {k: v for k, v in seen.items() if v >= cutoff}


def _save_seen(seen: dict) -> None:
    SEEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    SEEN_FILE.write_text(json.dumps(seen, indent=0, sort_keys=True), encoding="utf-8")


def render(findings: list[dict], today) -> str:
    parts = []
    for kind in dict.fromkeys(f["kind"] for f in findings):
        items = [f for f in findings if f["kind"] == kind]
        rows = "".join(f'<tr><td style="padding:3px 10px">{html.escape(f["platform"].title())}</td><td style="padding:3px 10px"><b>{html.escape(f["outlet"])}</b></td>'
                       f'<td style="padding:3px 10px">{html.escape(f["what"])}</td></tr>' for f in items[:ROWS_PER_KIND])
        more = f'<p style="color:#667085;margin:4px 10px">…and {len(items) - ROWS_PER_KIND} more</p>' if len(items) > ROWS_PER_KIND else ""
        parts.append(f'<h3 style="margin:18px 0 4px">{html.escape(kind)} · {len(items)}</h3><table style="border-collapse:collapse;font-size:13px">{rows}</table>{more}')
    return (f'<div style="font-family:Arial,sans-serif;max-width:900px"><h2 style="color:#c9302c">Numbers that look wrong · {today:%d %b}</h2>'
            f'<p>Check these before they go into a client report. Each is listed once; a later email only has new ones.</p>{"".join(parts)}'
            f'<p style="color:#667085">Payouts: open the Reconciliation page. Sales: compare the day with the partner dashboard; a wrong one can be '
            f'fetched again with the business job and ONLY_RES_IDS. Identical outlets: check both outlets\' ids in Brands &amp; Outlets.</p></div>')


def find_all(cur, today) -> list[dict]:
    data, names = _daily(cur, today - timedelta(days=RECENT_DAYS + BASE_DAYS + 1))
    return payout_findings(cur, today) + sales_findings(data, names, today) + same_findings(data, names, today)


def run_all(accounts: list[str], headless: bool = False, force: bool = False) -> bool:
    today = datetime.now(IST).date()
    with db.transaction() as cur:
        findings = find_all(cur, today)
    seen = _load_seen(today)
    new = [f for f in findings if f["key"] not in seen]
    log.info("odd data: %s finding(s), %s new", len(findings), len(new))
    if not new:
        return True
    for f in new:
        log.warning("odd data: %s · %s · %s · %s", f["kind"], f["platform"], f["outlet"], f["what"])
    to = [e.strip() for e in os.getenv("ALERT_OPS_EMAILS", "").split(",") if e.strip()]
    if not to:
        log.warning("odd data: ALERT_OPS_EMAILS is empty, so nothing was emailed")
        return True
    if not alerts.send_email(to, f"[SocialSpork collector] {len(new)} number(s) look wrong", render(new, today)):
        return False  # not marked as seen: the next run tries again
    seen.update({f["key"]: str(today) for f in new})
    _save_seen(seen)
    return True
