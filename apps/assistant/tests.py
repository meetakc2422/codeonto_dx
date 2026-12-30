import json

from django.test import SimpleTestCase, override_settings

from .graph import providers


class ProviderOrderTests(SimpleTestCase):
    @override_settings(ANTHROPIC_API_KEY="a", GEMINI_API_KEY="g", ASSISTANT_PROVIDER="anthropic", ASSISTANT_FALLBACK=True)
    def test_preferred_first_then_the_other(self):
        self.assertEqual(providers(), ["anthropic", "gemini"])

    @override_settings(ANTHROPIC_API_KEY="a", GEMINI_API_KEY="g", ASSISTANT_PROVIDER="gemini", ASSISTANT_FALLBACK=True)
    def test_gemini_can_be_the_preferred_one(self):
        self.assertEqual(providers(), ["gemini", "anthropic"])

    @override_settings(ANTHROPIC_API_KEY="a", GEMINI_API_KEY="g", ASSISTANT_PROVIDER="gemini", ASSISTANT_FALLBACK=False)
    def test_no_fallback_means_one_model(self):
        self.assertEqual(providers(), ["gemini"])

    @override_settings(ANTHROPIC_API_KEY="a", GEMINI_API_KEY="", ASSISTANT_PROVIDER="gemini", ASSISTANT_FALLBACK=True)
    def test_a_model_without_a_key_is_skipped(self):
        self.assertEqual(providers(), ["anthropic"])

    @override_settings(ANTHROPIC_API_KEY="", GEMINI_API_KEY="", ASSISTANT_PROVIDER="anthropic")
    def test_no_keys_means_none(self):
        self.assertEqual(providers(), [])


from langchain_core.messages import AIMessage  # noqa: E402

from . import graph, prompt  # noqa: E402


class PromptTests(SimpleTestCase):
    def test_compact_schema_is_short_and_keeps_every_column(self):
        text = prompt.compact_schema({"reviews": ["rating (integer)", "reviewed_at (timestamp with time zone)"], "alerts": ["title (text)"]})
        self.assertEqual(text, "reviews(rating int, reviewed_at ts)\nalerts(title text)")

    def test_fixed_part_has_no_per_request_text_so_it_can_be_cached(self):
        fixed, dynamic = prompt.parts("A user of client X", "ON PAGE Y", "Monday 17 November 2026, 12:00", 200, "reviews(rating int)")
        self.assertIn("SCHEMA", fixed)
        self.assertIn("reviews(rating int)", fixed)
        self.assertNotIn("client X", fixed)
        self.assertNotIn("17 November", fixed)
        self.assertIn("client X", dynamic)
        self.assertIn("17 November", dynamic)
        self.assertIn("ON PAGE Y", dynamic)

    def test_claude_gets_a_cache_marker_on_the_fixed_part_only(self):
        class ChatAnthropic:
            pass
        msg = graph._system_message(ChatAnthropic(), "fixed", "dynamic")
        self.assertEqual(msg.content[0]["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("cache_control", msg.content[1])

    def test_other_models_get_plain_text_fixed_part_first(self):
        class Other:
            pass
        self.assertEqual(graph._system_message(Other(), "fixed", "dynamic").content, "fixed\ndynamic")


class FakeModel:
    """Answers without calling any service, so a whole turn can run in a test."""
    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.system = messages[0]
        return AIMessage(content="Done.")


class TurnTests(SimpleTestCase):
    @override_settings(ANTHROPIC_API_KEY="a")
    def test_a_turn_runs_and_the_system_prompt_has_the_pieces(self):
        fake = FakeModel()
        answer, trace = graph.ask("hi", "t-1", None, "Codeonto staff", "", llm=fake)
        self.assertEqual(answer, "Done.")
        self.assertIn("Codeonto staff", fake.system.content)


class EmptyAnswerFake(FakeModel):
    def invoke(self, messages):
        return AIMessage(content=[{"type": "thinking", "thinking": "..."}])  # no text block: what a model that ran out of tokens returns


class EmptyAnswerTests(SimpleTestCase):
    def test_empty_answer_gives_the_friendly_text(self):
        answer, _ = graph.ask("hi", "t-2", None, "staff", "", llm=EmptyAnswerFake())
        self.assertIn("could not produce an answer", answer)

    def test_strict_raises_so_the_next_model_can_try(self):
        with self.assertRaises(graph.EmptyAnswer):
            graph.ask("hi", "t-3", None, "staff", "", llm=EmptyAnswerFake(), strict=True)


from unittest import mock  # noqa: E402

from django.contrib.auth import get_user_model  # noqa: E402
from django.test import TestCase  # noqa: E402
from rest_framework.test import APIClient  # noqa: E402

from apps.outlets.models import Client, ClientUser  # noqa: E402

from .models import AssistantLog  # noqa: E402


@override_settings(ANTHROPIC_API_KEY="a", ASSISTANT_DATABASE_URL="postgresql://x/y", ASSISTANT_SCOPE_SECRET="s")
class StaffOnlyTests(TestCase):
    """The assistant is for Compass staff only."""

    def _chat(self, user):
        api = APIClient()
        api.force_authenticate(user)
        with mock.patch("apps.assistant.graph.ask_stream", return_value=iter([("answer", ("The answer.", [{"sql": "SELECT 1"}]))])), \
                mock.patch("apps.assistant.graph.make_llm", return_value=object()):
            return api.post("/api/assistant/chat", {"message": "hi"}, format="json")

    def test_a_client_is_refused_even_as_client_admin(self):
        user = get_user_model().objects.create_user("cust", password="x")
        ClientUser.objects.create(user=user, client=Client.objects.create(name="Acme"), role="admin")
        res = self._chat(user)
        self.assertEqual(res.status_code, 403)

    def test_staff_gets_the_answer_and_no_queries(self):
        res = self._chat(get_user_model().objects.create_user("boss", password="x", is_staff=True))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["answer"], "The answer.")
        self.assertNotIn("queries", res.data)


class ToolThenAnswerFake(FakeModel):
    """Asks for one query, then answers."""
    calls = 0

    def invoke(self, messages):
        self.calls += 1
        if self.calls == 1:
            return AIMessage(content="", tool_calls=[{"name": "run_sql", "args": {"sql": "SELECT 1"}, "id": "c1"}])
        return AIMessage(content="Sales were 1.")


class StreamTurnTests(SimpleTestCase):
    def test_steps_come_before_the_answer(self):
        rows = {"columns": ["a"], "rows": [{"a": 1}], "truncated": False, "ms": 1}
        with mock.patch("apps.assistant.graph.db.run", return_value=rows):
            events = list(graph.ask_stream("sales?", "t-s1", None, "staff", "", llm=ToolThenAnswerFake()))
        self.assertEqual(events[:2], [("step", "Looking up your data"), ("step", "Found 1 row")])
        kind, (answer, trace) = events[-1]
        self.assertEqual((kind, answer, trace[0]["sql"]), ("answer", "Sales were 1.", "SELECT 1"))


def _events(body: bytes) -> list:
    out = []
    for block in body.decode().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if "event" in lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


@override_settings(ANTHROPIC_API_KEY="a", GEMINI_API_KEY="g", ASSISTANT_PROVIDER="anthropic", ASSISTANT_FALLBACK=True,
                   ASSISTANT_DATABASE_URL="postgresql://x/y", ASSISTANT_SCOPE_SECRET="s")
class StreamEndpointTests(TestCase):
    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(get_user_model().objects.create_user("boss", password="x", is_staff=True))

    def _ask(self, runs):
        """runs: one list of events (or an exception to raise after them) per model, in the order they are tried."""
        tries = iter(runs)

        def fake_stream(*args, **kwargs):
            for item in next(tries):
                if isinstance(item, Exception):
                    raise item
                yield item

        with mock.patch("apps.assistant.graph.ask_stream", side_effect=fake_stream), mock.patch("apps.assistant.graph.make_llm"):
            res = self.api.post("/api/assistant/chat/stream", {"message": "hi", "thread_id": "t1"}, format="json")
            body = b"".join(res.streaming_content)  # the stream runs only as it is read, so read it while the mocks are on
        self.assertEqual(res["Content-Type"], "text/event-stream")
        return _events(body)

    def test_steps_tokens_then_the_whole_answer(self):
        events = self._ask([[("step", "Looking up your data"), ("token", "Sales "), ("token", "rose."), ("answer", ("Sales rose.", []))]])
        self.assertEqual(events, [("step", "Looking up your data"), ("token", "Sales "), ("token", "rose."),
                                  ("done", {"answer": "Sales rose.", "thread_id": "t1"})])
        self.assertEqual(AssistantLog.objects.get().answer, "Sales rose.")

    def test_the_other_model_answers_when_the_first_fails_before_writing(self):
        events = self._ask([[("step", "Looking up your data"), RuntimeError("overloaded")], [("answer", ("From Gemini.", []))]])
        self.assertEqual(events[-1], ("done", {"answer": "From Gemini.", "thread_id": "t1"}))

    def test_a_failure_after_answer_text_is_an_error_not_a_second_answer(self):
        events = self._ask([[("token", "Sales "), RuntimeError("cut off")], [("answer", ("From Gemini.", []))]])
        self.assertEqual(events[-1][0], "error")
        self.assertTrue(AssistantLog.objects.get().error.startswith("RuntimeError"))

    def test_a_client_gets_a_plain_refusal(self):
        user = get_user_model().objects.create_user("cust", password="x")
        ClientUser.objects.create(user=user, client=Client.objects.create(name="Acme"), role="admin")
        self.api.force_authenticate(user)
        self.assertEqual(self.api.post("/api/assistant/chat/stream", {"message": "hi"}, format="json").status_code, 403)


class MakeLlmTests(SimpleTestCase):
    @override_settings(ANTHROPIC_API_KEY="a", ASSISTANT_MODEL="claude-sonnet-5-5")
    def test_claude_is_built_without_a_temperature_it_would_refuse(self):
        llm = graph.make_llm("anthropic")
        self.assertEqual(llm.model, "claude-sonnet-5-5")


class DemoClientTests(TestCase):
    """The demo client's made-up figures stay out of staff answers, and are the only ones seen while its brand is open."""

    def setUp(self):
        from apps.masters.models import Industry
        from apps.outlets.models import Brand

        industry, _ = Industry.objects.get_or_create(code="fnb", defaults={"name": "Food"})
        self.real, self.demo = Client.objects.create(name="Acme"), Client.objects.create(name="Demo", is_demo=True)
        self.brands = {c: Brand.objects.create(client=c, name=f"{c.name} Brand", industry=industry) for c in (self.real, self.demo)}
        self.staff = get_user_model().objects.create_user("boss", password="x", is_staff=True)

    def _seen(self, client_id):
        from django.db import connection

        from .db import scope_value

        with override_settings(ASSISTANT_SCOPE_SECRET="s"), connection.cursor() as cur:
            cur.execute("DELETE FROM assistant.scope_secret")
            cur.execute("INSERT INTO assistant.scope_secret VALUES ('s')")
            cur.execute("SELECT set_config('app.scope', %s, true)", [scope_value(client_id)])
            cur.execute("SELECT name FROM assistant.clients UNION ALL SELECT brand FROM assistant.brands")
            return {n for (n,) in cur.fetchall()} & {"Acme", "Demo", "Acme Brand", "Demo Brand"}

    def test_the_database_leaves_the_demo_client_out_for_staff(self):
        self.assertEqual(self._seen(None), {"Acme", "Acme Brand"})
        self.assertEqual(self._seen(self.demo.pk), {"Demo", "Demo Brand"})
        Client.objects.update(is_demo=False)
        self.assertEqual(self._seen(None), {"Acme", "Demo", "Acme Brand", "Demo Brand"})

    @override_settings(ANTHROPIC_API_KEY="a", ASSISTANT_DATABASE_URL="postgresql://x/y", ASSISTANT_SCOPE_SECRET="s")
    def test_looking_at_the_demo_brand_shows_the_demo_only(self):
        api = APIClient()
        api.force_authenticate(self.staff)
        for client, scope in ((self.real, None), (self.demo, self.demo.pk)):
            with mock.patch("apps.assistant.graph.ask_stream", return_value=iter([("answer", ("Yes.", []))])) as asked, mock.patch("apps.assistant.graph.make_llm"):
                api.post("/api/assistant/chat", {"message": "hi", "context": {"brand_id": self.brands[client].pk}}, format="json")
            self.assertEqual(asked.call_args.args[2], scope)
