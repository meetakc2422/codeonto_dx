import base64
import json
import logging
import time
import uuid
from datetime import timedelta

from django.conf import settings
from django.http import StreamingHttpResponse
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.outlets import access
from apps.outlets.models import Brand

from .models import AssistantLog


def _who(user):
    if access.is_staff(user):
        return None, "A Codeonto staff member. They may see every client's data."
    m = access.membership(user)
    if m.is_outlet_limited:
        return m.client_id, f"A manager at the client '{m.client.name}'. They may see only the outlets assigned to them."
    return m.client_id, f"A user of the client '{m.client.name}'. They may see only that client's data."


def _prepare(request):
    """Checks and context shared by both endpoints. Returns (Response to send instead, None) or (None, run kwargs)."""
    if not access.is_staff(request.user):
        return Response({"detail": "The assistant is not available."}, status=403), None
    message = (request.data.get("message") or "").strip()
    if not message:
        return Response({"detail": "Write a question first"}, status=400), None
    if len(message) > 2000:
        return Response({"detail": "Please keep the question under 2000 characters"}, status=400), None
    if not (settings.ANTHROPIC_API_KEY or settings.GEMINI_API_KEY) or not settings.ASSISTANT_DATABASE_URL or not settings.ASSISTANT_SCOPE_SECRET:
        # setup steps are for us, not the client: ANTHROPIC_API_KEY (and/or GEMINI_API_KEY) in .env, then `manage.py setup_assistant_role`
        return Response({"detail": "Not configured yet", "code": "not_configured"}, status=503), None
    recent = AssistantLog.objects.filter(user=request.user, created_at__gte=timezone.now() - timedelta(hours=1)).count()
    if recent >= settings.ASSISTANT_MESSAGES_PER_HOUR:
        return Response({"detail": "You have reached the hourly limit for assistant questions. Try again later."}, status=429), None

    client_id, who = _who(request.user)
    ctx = request.data.get("context") or {}
    page = ""
    brand = access.brands_for(request.user).filter(pk=ctx.get("brand_id")).first() if str(ctx.get("brand_id") or "").isdigit() else None
    if brand:
        page = (f"THE USER IS LOOKING AT: brand '{brand.name}' (id {brand.id})"
                + (f", outlet id{'s' if ',' in str(ctx['outlet_id']) else ''} {ctx['outlet_id']}"
                   if str(ctx.get("outlet_id") or "").replace(",", "").isdigit() else ", all outlets")
                + (f", dates {ctx.get('start')} to {ctx.get('end')}" if ctx.get("start") and ctx.get("end") else "")
                + (f", on the '{ctx['page']}' page" if ctx.get("page") else "")
                + ". Questions like 'this month' or 'my outlets' refer to this view unless they say otherwise.")
    if client_id is None and brand and brand.client.is_demo:  # showing the product on the demo client: its data alone, never next to real clients
        client_id = brand.client_id
        who = ("A SocialSpork staff member looking at the demo client, whose data is made up. Only the demo client can be seen from here: "
               "for a question about real clients, tell them to pick a real brand at the top of the page first.")
    return None, {"user": request.user, "message": message, "client_id": client_id, "who": who, "page": page,
                  "outlet_ids": access.outlet_limit(request.user), "thread_id": str(request.data.get("thread_id") or uuid.uuid4())}


def _run(user, message, client_id, who, page, outlet_ids, thread_id):
    """One turn, as events: ("step", text), ("token", text), then ("answer", text) or ("error", text). Data behind the answer comes as
    ("file", {name, content}) just before it: an Excel, its content in base64. Logged either way.
    The preferred model goes first; the other one gets the question only if the first one failed before any answer text was sent."""
    from .graph import ask_stream, make_llm, providers

    started = time.time()
    log = AssistantLog(user=user, client_id=client_id, question=message)
    # the outlets are part of the key so a thread can't recall answers from outlets the manager has since lost
    scope = f"c{client_id or ''}" + ("" if outlet_ids is None else "o" + ",".join(map(str, sorted(outlet_ids))))
    sent_text = False
    try:
        models = providers()
        for i, provider in enumerate(models):
            try:
                for kind, data in ask_stream(message, f"{user.id}:{scope}:{thread_id}", client_id, who, page, llm=make_llm(provider),
                                             outlet_ids=outlet_ids, strict=i < len(models) - 1):  # an empty answer goes to the next model
                    if kind == "answer":
                        answer, trace = data
                    else:
                        sent_text = sent_text or kind == "token"
                        yield kind, data
                break
            except Exception as e:
                if i == len(models) - 1 or sent_text:  # half an answer is already on the page: another model would start over
                    raise
                logging.getLogger(__name__).warning("assistant: %s failed (%s: %s); trying the next model", provider, type(e).__name__, str(e)[:200])
                yield "step", "Trying again"
        log.answer, log.queries = answer, [{k: v for k, v in q.items() if k != "rows"} for q in trace]
    except Exception as e:
        logging.getLogger(__name__).exception("assistant failed")  # the full error goes to the server log (journalctl), not only to the table
        log.error = f"{type(e).__name__}: {e}"[:1000]
        log.duration_ms = int((time.time() - started) * 1000)
        log.save()
        yield "error", "The assistant hit a problem answering that. Please try again."
        return
    log.duration_ms = int((time.time() - started) * 1000)
    log.save()
    if file := _file(message, answer, trace):
        yield "file", file
    yield "answer", answer


def _file(question, answer, trace):
    """The Excel of an answer, or None when it has no data. A file that can't be made never costs the user the answer."""
    from . import graph, sheet

    if answer in (graph.TOO_BROAD, graph.NO_ANSWER):
        return None
    try:
        made = sheet.build(question, answer, trace)
    except Exception:
        logging.getLogger(__name__).exception("assistant: the Excel failed")
        return None
    return made and {"name": made["name"], "content": base64.b64encode(made["content"]).decode()}


@api_view(["POST"])
def chat(request):
    """{message, thread_id?, context?: {brand_id, outlet_id, start, end, page}} -> {answer, thread_id}. Compass staff only while the assistant is not ready for clients."""
    refused, run = _prepare(request)
    if refused:
        return refused
    for kind, data in _run(**run):
        if kind == "error":
            return Response({"detail": data}, status=502)
        if kind == "answer":
            return Response({"answer": data, "thread_id": run["thread_id"]})


def _sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@api_view(["POST"])
def chat_stream(request):
    """Same question as chat, answered as Server-Sent Events while the assistant works:
        event: step   data: "Looking up your data"     progress, one line at a time
        event: token  data: "Sales "                   answer text as it is written (a step after tokens means they were a draft)
        event: done   data: {answer, thread_id, file?} the whole answer: show this one. file: {name, content}, an Excel in base64, only when there is data
        event: error  data: {detail}
    Refusals (not staff, empty question, hourly limit, not configured) are plain JSON with their status code, as in chat."""
    refused, run = _prepare(request)
    if refused:
        return refused

    def events():
        extra = {}
        yield ": start\n\n"  # sends the headers at once, so the page knows the question was taken
        for kind, data in _run(**run):
            if kind == "file":
                extra = {"file": data}
            elif kind == "answer":
                yield _sse("done", {"answer": data, "thread_id": run["thread_id"], **extra})
            elif kind == "error":
                yield _sse("error", {"detail": data})
            else:
                yield _sse(kind, data)

    res = StreamingHttpResponse(events(), content_type="text/event-stream")
    res["Cache-Control"] = "no-cache"
    res["X-Accel-Buffering"] = "no"  # nginx would otherwise hold the events back until the whole answer is ready
    return res
