"""Dining payout cycles from the partner site, with rows shaped like Zomato's answers (made-up ids). Run from collector/:
    ./.venv/bin/python -m unittest tests.test_dining_cycles
"""

import sys
import unittest
from contextlib import contextmanager
from unittest import mock
from datetime import date
from decimal import Decimal as D
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from zomato import dining_cycles as job  # noqa: E402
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

    def test_advance_reversed_cycle_checks_against_zomatos_net_receivable(self):
        """Gonzo, paid 16 Nov: every order was paid early and reversed, so Zomato pays 0 and its panel deducts no ads, while the
        rows still list the ads. Re-adding the rows is short by the ads; Zomato's own net receivable matches the payout."""
        reverse = {"type": "Deduction", "details": "ADVANCE_REVERSE", "orderId": "1", "date": "10 Nov'26", "netAmount": "-₹1,927.70"}
        cycle = parse_cycle({**CYCLE, "payoutAmount": "₹0"})
        d = parse_details({**DATA, "otherDeductionRows": [reverse]}, cycle)
        self.assertEqual((d["difference"], d["complete"]), (D("200.00"), False))  # rows alone: short by the ad
        panel = parse_summary([{"type": "NET_RECEIVABLE", "label": "Net Receivable [A+B-C-D]", "value": "₹0.02", "valueType": "add", "items": []}])
        job.settle(d, cycle, panel)
        self.assertEqual((d["difference"], d["complete"]), (D("-0.02"), True))

    def test_without_a_panel_the_rows_decide(self):
        cycle = parse_cycle({**CYCLE, "payoutAmount": "₹1,000"})
        d = parse_details(DATA, cycle)
        job.settle(d, cycle, [])
        self.assertFalse(d["complete"])

    def test_money_really_missing_still_shows(self):
        cycle = parse_cycle({**CYCLE, "payoutAmount": "₹500"})
        d = parse_details(DATA, cycle)
        job.settle(d, cycle, parse_summary([{"type": "NET_RECEIVABLE", "label": "Net Receivable", "value": "₹1,727.70", "items": []}]))
        self.assertEqual((d["difference"], d["complete"]), (D("-1227.70"), False))


class FormatChanges(unittest.TestCase):
    def check(self, data):
        cycle = parse_cycle(CYCLE)
        job.check_details(data, parse_details(data, cycle), cycle)

    def test_the_known_shape_passes(self):
        self.check(DATA)
        self.assertEqual(len(job.read_cycles({"pastCycles": [CYCLE]})), 1)
        self.assertEqual(job.read_cycles({"pastCycles": None}), [])

    def test_renamed_cycle_list_or_field(self):
        self.assertRaises(job.NoCycleList, job.read_cycles, {"cycles": [CYCLE]})
        renamed = {k: v for k, v in CYCLE.items() if k != "payoutAmount"}
        self.assertRaises(job.FormatChanged, job.read_cycles, {"pastCycles": [renamed]})

    def test_renamed_rows_or_amounts_are_not_saved(self):
        self.assertRaises(job.FormatChanged, self.check, {**DATA, "orderRows": []})
        self.assertRaises(job.FormatChanged, self.check, {**DATA, "orderRows": [{**ORDER, "netRevenue": None}]})
        self.assertRaises(job.FormatChanged, self.check, {**DATA, "adsRows": [{"type": "Deduction", "value": "-₹200"}]})


class RefusedOutlets(unittest.TestCase):
    """No database or Zomato: the stores and answers are stand-ins."""

    def run_job(self, owned):
        stores = [{"outlet_id": i, "res_id": i, "account_id": 1, "brand": "B", "outlet_name": "O"} for i in (1, 2, 3, 4)]
        asked = []

        class Cursor:
            def execute(self, sql, *a):
                self.rows = stores if "brand_outlets" in sql else []

            def fetchall(self):
                return self.rows

        @contextmanager
        def transaction():
            yield Cursor()

        def fetch(cookies, res_id, start, end):
            asked.append(res_id)
            if res_id not in owned:
                raise PermissionError("refused")
            return []

        with mock.patch.object(job.db, "transaction", transaction), mock.patch.object(job.db, "get_account", return_value={"id": 1, "label": "main"}), \
                mock.patch.object(job.db, "load_credentials", return_value={"a": "b"}), mock.patch.object(job, "fetch_cycles", fetch), \
                mock.patch.object(job, "require_env"), mock.patch.object(job.cfg, "keep_stores", lambda s: s), mock.patch.object(job.alerts, "incident") as alert:
            ok = job.run_all(["main"])
        return ok, asked, alert.call_count

    def test_an_outlet_of_another_login_does_not_stop_the_rest(self):
        ok, asked, alerts = self.run_job(owned={"1", "3", "4"})
        self.assertEqual((ok, alerts), (True, 0))
        self.assertTrue({"3", "4"} <= set(asked))

    def test_a_refusal_on_the_first_outlet_is_not_taken_as_expired(self):
        ok, asked, alerts = self.run_job(owned={"2", "3", "4"})
        self.assertEqual((ok, alerts, asked), (True, 0, ["1", "2", "3", "4"]))

    def test_a_dead_login_is_reported_once(self):
        ok, _, alerts = self.run_job(owned=set())
        self.assertEqual((ok, alerts), (False, 1))


if __name__ == "__main__":
    unittest.main()
