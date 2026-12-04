"""Dining payout cycles from the partner site, with rows shaped like Zomato's answers (made-up ids). Run from collector/:
    ./.venv/bin/python -m unittest tests.test_dining_cycles
"""

import sys
import unittest
from datetime import date
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato.dining_cycles import parse_cycle, parse_details, parse_summary  # noqa: E402

CYCLE = {"timePeriod": "28 Nov'26 - 29 Nov'26", "payoutDate": "02 Dec'26", "completePayoutDate": "2026-12-02", "isEstimated": False,
         "status": "PAID", "payoutAmount": "₹1,727.70", "utr": "UTR1", "numberOfTransactions": 2}
ORDER = {"transactionId": "1", "date": "28 Nov'26", "transactionType": "Sale", "billAmount": "₹1,124", "commissionableAmount": "₹1,011.6",
         "commission": "₹47.74", "netRevenue": "₹963.85"}
AD = {"type": "Deduction", "campaignId": "7", "orderId": "ABC", "date": "01 Nov'26", "utr": "UTR2", "netAmount": "-₹200"}
DATA = {"summary": {"transactionCount": 2, "grossTotal": "₹2,248", "adsNetAdditionDeduction": "-₹200", "otherNetAdditionDeduction": "₹0"},
        "orderRows": [ORDER, {**ORDER, "transactionId": "2"}], "adsRows": [AD], "otherDeductionRows": []}


class DiningCycles(unittest.TestCase):
    def test_cycle(self):
        c = parse_cycle(CYCLE)
        self.assertEqual((c["payout_date"], c["start_date"], c["end_date"], c["payout_amount"], c["order_count"]),
                         (date(2026, 12, 2), date(2026, 11, 28), date(2026, 11, 29), D("1727.70"), 2))

    def test_one_day_period(self):
        c = parse_cycle({**CYCLE, "timePeriod": "28 Nov'26"})
        self.assertEqual((c["start_date"], c["end_date"]), (date(2026, 11, 28), date(2026, 11, 28)))

    def test_rows_add_up_to_the_payout(self):
        d = parse_details(DATA, parse_cycle(CYCLE))
        self.assertEqual((d["ads_net"], d["other_net"], d["difference"], d["complete"]), (D("-200"), D("0"), D("0.00"), True))
        self.assertEqual((d["lines"][0]["kind"], d["lines"][0]["amount"], d["lines"][0]["line_date"]), ("DEDUCTION", D("-200"), date(2026, 11, 1)))

    def test_a_missing_order_is_not_complete(self):
        d = parse_details({**DATA, "orderRows": [ORDER]}, parse_cycle(CYCLE))
        self.assertFalse(d["complete"])

    def test_a_carried_forward_cycle_pays_nothing_and_still_adds_up(self):
        reverse = {"type": "Deduction", "details": "ADVANCE_REVERSE", "orderId": "1", "date": "14 Nov'26", "netAmount": "-₹1,927.70"}
        cycle = parse_cycle({**CYCLE, "status": "CARRIED FORWARD", "payoutAmount": "₹0"})
        d = parse_details({**DATA, "otherDeductionRows": [reverse]}, cycle)
        self.assertEqual((d["difference"], d["complete"], d["lines"][1]["details"]), (D("0"), True, "ADVANCE_REVERSE"))

    def test_payout_details_panel(self):
        p = parse_summary([{"type": "TOTAL_ADDITIONS", "label": "Total Additions [B]", "value": "₹1,100", "valueType": "add",
                            "items": [{"type": "FORFEIT_AMOUNT", "label": "Forfeit Amount", "value": "₹100"}]}])
        self.assertEqual((p[0]["value"], p[0]["tone"], p[0]["items"][0]["value"]), (1100.0, "add", 100.0))


if __name__ == "__main__":
    unittest.main()
