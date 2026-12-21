"""Compare a client's Zomato payouts as the dashboard holds them with what Zomato says now, for one month.

Read only: nothing is written to the database, and no session is marked expired.

    python check_payouts.py --client azure --month 2026-11
    python check_payouts.py --client azure --month 2026-11 --res-id 22170894,18727383

Two checks per outlet:
  1. every past payout cycle ending in the month: is it in the dashboard, with the same amount and status?
  2. Zomato's own statement for the calendar month against the one saved for the Reconciliation page
Writes payout-check-<client>-<month>.csv and prints what does not match.
"""

import argparse
import csv
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from core import db  # noqa: E402
from zomato import payouts  # noqa: E402
from zomato.outlets import _cookies  # noqa: E402

TOLERANCE = Decimal("1.00")
COLUMNS = ["outlet", "brand", "res_id", "check", "period", "zomato", "dashboard", "difference", "result", "note"]


def compare(zomato: list[dict], ours: list[dict]) -> list[dict]:
    """Cycles from both sides, matched on their dates."""
    theirs = {(c["start_date"], c["end_date"]): c for c in zomato}
    mine = {(c["start_date"], c["end_date"]): c for c in ours}
    out = []
    for key in sorted(set(theirs) | set(mine)):
        z, d = theirs.get(key), mine.get(key)
        row = {"check": "payout", "period": f"{key[0]} to {key[1]}", "zomato": z and z["net_payout"], "dashboard": d and d["net_payout"],
               "difference": None, "note": ""}
        if not d:
            row["result"] = "MISSING IN DASHBOARD"
        elif not z:
            row["result"], row["note"] = "NOT IN ZOMATO'S PAST LIST", f"dashboard status {d['status']}"
        else:
            row.update(amounts(z["net_payout"], d["net_payout"]))
            if row["result"] == "OK" and z["status"] != (d["status"] or "").strip().upper():
                row["result"], row["note"] = "STATUS DIFFERS", f"Zomato {z['status']}, dashboard {d['status']}"
        out.append(row)
    return out


def amounts(zomato, dashboard) -> dict:
    if zomato is None or dashboard is None:
        return {"result": "OK" if zomato is None and dashboard is None else "AMOUNT MISSING", "difference": None}
    difference = Decimal(dashboard) - Decimal(zomato)
    return {"result": "OK" if abs(difference) <= TOLERANCE else "AMOUNT DIFFERS", "difference": difference}


def check_outlet(cookies: dict, outlet: dict, first: date, last: date) -> list[dict]:
    res_id = str(outlet["res_id"])
    listed = payouts.fetch_cycles(cookies, res_id, first - timedelta(days=7), last + timedelta(days=7))
    with db.transaction() as cur:
        cur.execute("""SELECT start_date, end_date, net_payout, status FROM payout_cycles
                       WHERE outlet_id = %s AND platform = 'zomato' AND end_date BETWEEN %s AND %s""", (outlet["outlet_id"], first, last))
        ours = cur.fetchall()
        cur.execute("SELECT net_payout, end_date, fetched_at FROM payout_months WHERE outlet_id = %s AND month = %s", (outlet["outlet_id"], first))
        saved = cur.fetchone()
    rows = compare([c for c in listed if first <= c["end_date"] <= last], ours)
    statement = payouts.fetch_month(cookies, res_id, first, last)
    z, d = statement and statement["net_payout"], saved and saved["net_payout"]
    month = {"check": "month statement", "period": f"{first} to {last}", "zomato": z, "dashboard": d, "note": "", **amounts(z, d)}
    if saved:
        month["note"] = f"saved {saved['fetched_at']:%d %b %H:%M}"
    return rows + [month]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client", required=True, help="part of the client's name, e.g. azure")
    ap.add_argument("--month", required=True, metavar="YYYY-MM")
    ap.add_argument("--res-id", help="only these Zomato ids, comma separated")
    args = ap.parse_args()
    first = date.fromisoformat(f"{args.month}-01")
    last = min((first + timedelta(days=32)).replace(day=1) - timedelta(days=1), date.today() - timedelta(days=1))

    with db.transaction() as cur:
        cur.execute("SELECT id, name FROM clients WHERE name ILIKE %s", (f"%{args.client}%",))
        clients = cur.fetchall()
        if len(clients) != 1:
            print(f"--client must match one client; '{args.client}' matches: {', '.join(c['name'] for c in clients) or 'none'}")
            return 2
        cur.execute("""SELECT bo.id AS outlet_id, bo.zomato_res_id AS res_id, bo.outlet_name, bo.area, b.name AS brand, z.account_id
                       FROM brand_outlets bo JOIN brands b ON b.id = bo.brand_id JOIN zomato_outlets z ON z.res_id = bo.zomato_res_id
                       WHERE b.client_id = %s AND bo.is_active ORDER BY b.name, bo.outlet_name""", (clients[0]["id"],))
        outlets = cur.fetchall()
        cur.execute("SELECT id, label, credentials_ref, is_active, client_id, only_ids FROM platform_accounts WHERE platform_id = 'zomato'")
        accounts = {a["id"]: a for a in cur.fetchall()}
    if args.res_id:
        wanted = {x.strip() for x in args.res_id.split(",")}
        outlets = [o for o in outlets if str(o["res_id"]) in wanted]
    main_account = next((a for a in accounts.values() if a["label"] == "main"), None)

    results, cookies, expired = [], {}, set()
    print(f"{clients[0]['name']}: {len(outlets)} Zomato outlets, {first} to {last}")
    for n, o in enumerate(outlets, 1):
        who = {"outlet": o["area"] or o["outlet_name"], "brand": o["brand"], "res_id": o["res_id"]}
        account = accounts.get(o["account_id"]) or main_account
        print(f"  [{n}/{len(outlets)}] {who['brand']} · {who['outlet']} ({who['res_id']})", flush=True)
        try:
            if not account:
                raise RuntimeError("no Zomato login for this outlet")
            if account["id"] in expired:
                raise PermissionError(f"login '{account['label']}' has expired")
            if account["id"] not in cookies:
                cookies[account["id"]] = _cookies(db.load_credentials(account))
            rows = check_outlet(cookies[account["id"]], o, first, last)
        except payouts.RateLimited:
            print("Zomato is rate limiting; stopping. Run again later.")
            break
        except Exception as e:  # noqa: BLE001  one outlet must not stop the check
            if isinstance(e, PermissionError):
                expired.add(account["id"])
            why = "this login has no access to its payouts" if isinstance(e, payouts.NoFinanceAccess) else str(e)
            rows = [{"check": "not checked", "result": "NOT CHECKED", "note": why[:200]}]
        results += [{**who, **r} for r in rows]

    path = HERE / f"payout-check-{args.client.lower().replace(' ', '-')}-{args.month}.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, restval="")
        w.writeheader()
        w.writerows(results)
    bad = [r for r in results if r["result"] != "OK"]
    checked = {r["res_id"] for r in results if r["result"] != "NOT CHECKED"}
    print(f"\nChecked {len(checked)} of {len(outlets)} outlets: {len(results) - len(bad)} matching lines, {len(bad)} to look at")
    for r in bad[:40]:
        print(f"  {r['result']}: {r['brand']} · {r['outlet']} ({r['res_id']}) {r.get('period', '')} "
              f"zomato={r.get('zomato')} dashboard={r.get('dashboard')} {r.get('note', '')}")
    print(f"Full list: {path}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
