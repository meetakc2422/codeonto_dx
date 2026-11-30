"""Read-only look at Zomato's payout sheets: for some res ids, download each one's latest paid payout reports and print only the
Order Level header rows (the column numbers, names and formulas Zomato prints). Saves nothing; no order rows are printed.

    .venv\\Scripts\\python inspect_payout_sheet.py 18922907 20945285 --last 3
"""

import argparse
import io
import sys
from datetime import date, timedelta

from core import db
from zomato import payouts as P


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("res_ids", nargs="+")
    ap.add_argument("--last", type=int, default=3, help="how many of the latest paid payouts per res id")
    args = ap.parse_args()
    from openpyxl import load_workbook

    with db.transaction() as cur:
        cur.execute("""SELECT z.res_id, a.* FROM zomato_outlets z JOIN platform_accounts a ON a.id = z.account_id
                       WHERE z.res_id = ANY(%s)""", (args.res_ids,))
        rows = cur.fetchall()
    if not rows:
        print("None of these res ids is in this database.")
        return 1
    for r in rows:
        try:
            cookies = P._cookies(db.load_credentials(r))
            end = date.today()
            cycles = P.fetch_cycles(cookies, str(r["res_id"]), end - timedelta(days=60), end)
        except Exception as e:
            print(f"{r['res_id']}: could not list payouts: {type(e).__name__}: {str(e)[:120]}")
            continue
        for c in [c for c in cycles if str(c.get("status", "")).upper() == "PAID"][: args.last]:
            content = P.fetch_report(cookies, str(r["res_id"]), c)
            if not content:
                print(f"{r['res_id']} {c['start_date']}..{c['end_date']}: report not ready")
                continue
            wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
            print(f"== {r['res_id']}  {c['start_date']} to {c['end_date']}  tabs: {wb.sheetnames}")
            if "Order Level" not in wb.sheetnames:
                continue
            sheet = list(wb["Order Level"].iter_rows(values_only=True))
            at = next((i for i, row in enumerate(sheet[:30]) if "order id" in {P._header(x) for x in row}), None)
            if at is None:
                print("   no Order ID row")
                continue
            for i in range(max(0, at - 3), at + 1):  # the group titles, the column numbers, the names and formulas
                print(f"   row {i}: " + " ; ".join(str(x).replace("\n", " | ")[:90] for x in sheet[i] if x is not None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
