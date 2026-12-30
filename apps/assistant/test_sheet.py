import base64
import json
from datetime import date, datetime
from io import BytesIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from openpyxl import load_workbook
from rest_framework.test import APIClient

from . import graph, sheet
from .tests import _events

ANSWER = """Sales fell.

| Outlet | Net sales | Change |
|---|---:|---|
| **Aerocity** | ₹1,23,456.50 | -12.5% |
| =Saket | ₹900 | – |

Done."""


def q(rows, title="Full data", **more):
    return {"sql": "SELECT 1", "sheet": title, "columns": list(rows[0]) if rows else [], "rows": rows, "truncated": False, **more}


def book(*args):
    return load_workbook(BytesIO(sheet.build(*args)["content"]))


class SheetTests(SimpleTestCase):
    def test_the_answers_table_has_real_numbers(self):
        ws = book("Sales?", ANSWER, [])["Answer"]
        self.assertEqual([c.value for c in ws[4]], ["Outlet", "Net sales", "Change"])
        self.assertEqual([c.value for c in ws[5]], ["Aerocity", 123456.5, -0.125])
        self.assertEqual((ws["B5"].number_format, ws["C5"].number_format), ('"₹"#,##0.00', "0.0%"))
        self.assertEqual((ws["A6"].value, ws["A6"].data_type, ws["C6"].value), ("=Saket", "s", "–"))

    def test_what_is_not_plainly_a_number_stays_as_written(self):
        for t in ("₹1.2L", "9 Dec", "0123", "12-15", "5 (+2%)", "123456789012345678", "-"):
            self.assertEqual(sheet.typed(t), (t, None))
        self.assertEqual(sheet.typed("+₹1,200"), (1200, '"₹"#,##0'))
        self.assertEqual(sheet.typed("₹-50"), (-50, '"₹"#,##0'))

    def test_every_row_of_the_query_with_dates_in_indian_time(self):
        rows = [{"outlet_id": 7, "brand": "A", "zomato_res_id": 1234567, "metric_date": "2026-12-01", "seen": "2026-12-01T20:00:00+00:00", "net_sales": 10.5 + i}
                for i in range(120)]
        ws = book("Sales?", "It rose.", [q(rows)])["Full data"]
        self.assertEqual([c.value for c in ws[4]], ["Brand", "Zomato res ID", "Metric date", "Seen", "Net sales"])
        self.assertEqual([c.value for c in ws[5]], ["A", 1234567, datetime(2026, 12, 1), datetime(2026, 12, 2, 1, 30), 10.5])
        self.assertEqual((ws.max_row, ws["B5"].number_format), (124, "0"))
        self.assertEqual(sheet.value_of("2026-12-01", "d")[0], date(2026, 12, 1))

    def test_no_file_when_there_is_no_data(self):
        for trace in ([], [q([])], [q([{"total": 5}])], [q([{"total": None}, {"total": None}])], [{"sql": "x", "sheet": "x", "error": "bad"}],
                      [q([{"kpi_name": "ROAS"}, {"kpi_name": "AOV"}], "")], [q([{"outlet_id": 1}, {"outlet_id": 2}])]):
            self.assertIsNone(sheet.build("What is ROAS?", "It is the ad return.", trace))
        self.assertIsNotNone(sheet.build("My outlets?", "Two.", [q([{"brand": "A"}, {"brand": "B"}])]))

    def test_checks_and_repeats_are_left_out_and_sheets_carry_their_names(self):
        rows = [{"brand": "A", "orders": 1}, {"brand": "B", "orders": 2}]
        self.assertEqual(book("x", "y", [q(rows, ""), q(rows, "Orders"), q(rows, "Orders again")]).sheetnames, ["Orders"])
        self.assertEqual(book("x", "y", [q(rows, "Orders"), q(rows[:1], "Orders")])["Orders"].max_row, 5)  # the second try replaces the first
        names = book("x", ANSWER, [q(rows, "Sales: by day / outlet [all] and platform"), q([{"a": 1, "b": 2}], "answer")]).sheetnames
        self.assertEqual((names[0], names[1], len(names)), ("Answer", "Sales  by day   outlet  all", 3))

    def test_a_cut_list_says_so(self):
        ws = book("x", ANSWER, [q([{"a": 1}, {"a": 2}], truncated=True)])["Full data"]
        self.assertIn("Only the first 2 rows", ws["A1"].value)


class RunSqlTests(SimpleTestCase):
    def _run(self, done, cut=False, **args):
        trace = [{}] * done
        res = {"columns": ["a"], "rows": [{"a": i} for i in range(60)], "truncated": cut, "ms": 1}
        with mock.patch("apps.assistant.graph.db.run", return_value=res):
            said = graph._tools(None, trace)[1].invoke({"sql": "SELECT 1", **args})
        return json.loads(said), trace[-1]

    def test_the_file_gets_every_row_and_the_model_is_told_so(self):
        said, entry = self._run(0, excel_sheet="Sales")
        self.assertEqual((len(said["rows"]), len(entry["rows"]), entry["sheet"]), (40, 60, "Sales"))
        self.assertIn("answer now", said["note"])
        self.assertIn("Aggregate", self._run(0)[0]["note"])
        self.assertIn("not the full list", self._run(0, cut=True, excel_sheet="Sales")[0]["note"])

    def test_the_model_is_told_to_answer_before_its_steps_run_out(self):
        self.assertIn("Only 1 more query", self._run(graph.QUERY_LIMIT - 2)[0]["note"])
        self.assertIn("write the answer now", self._run(graph.QUERY_LIMIT - 1)[0]["note"])


@override_settings(ANTHROPIC_API_KEY="a", GEMINI_API_KEY="", ASSISTANT_DATABASE_URL="postgresql://x/y", ASSISTANT_SCOPE_SECRET="s")
class FileInTheStreamTests(TestCase):
    def _done(self, answer, trace):
        api = APIClient()
        api.force_authenticate(get_user_model().objects.create_user(f"boss{get_user_model().objects.count()}", password="x", is_staff=True))
        with mock.patch("apps.assistant.graph.ask_stream", return_value=iter([("answer", (answer, trace))])), mock.patch("apps.assistant.graph.make_llm"):
            res = api.post("/api/assistant/chat/stream", {"message": "Sales by outlet?"}, format="json")
            events = _events(b"".join(res.streaming_content))
        self.assertEqual([e for e, _ in events], ["done"])
        return events[0][1]

    def test_the_file_comes_with_the_answer(self):
        done = self._done(ANSWER, [q([{"a": 1}, {"a": 2}])])
        self.assertTrue(done["file"]["name"].startswith("sales-by-outlet-2"))
        self.assertEqual(load_workbook(BytesIO(base64.b64decode(done["file"]["content"]))).sheetnames, ["Answer", "Full data"])

    def test_no_file_for_words_only_or_a_question_not_answered(self):
        self.assertNotIn("file", self._done("ROAS is the ad return.", []))
        self.assertNotIn("file", self._done(graph.TOO_BROAD, [q([{"a": 1}, {"a": 2}])]))

    def test_a_file_that_fails_does_not_cost_the_answer(self):
        with mock.patch("apps.assistant.sheet.build", side_effect=ValueError("x")), self.assertLogs("apps.assistant.api", "ERROR"):
            done = self._done(ANSWER, [])
        self.assertEqual((done["answer"], "file" in done), (ANSWER, False))
