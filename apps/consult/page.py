"""The owner's page for one day's consultation: /c/<token>, linked from the WhatsApp message's button and the email. No login:
the address is long and random, and it works for LINK_DAYS after sending, then shows only "expired". A page that has not been sent
yet (a preview) opens only for Compass staff.

It shows the colour-marked findings, what to do about each, and plays the same thing as a voice note in English or Hindi. The voice
note is made the first time someone taps Play (so we only pay for notes that are heard), kept for the rest of the week, then deleted.
Everything on the page works without the voice service; only the Play button needs it.
"""

import base64
import logging
import re
import wave
from pathlib import Path

import requests
from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.utils.html import escape
from django.views.decorators.http import require_GET

from apps.alerts.notify import IST

from . import rules, service
from .models import Consultation, ConsultSetting

log = logging.getLogger(__name__)
ORDINAL = {"en": ["First", "Second", "Third"], "hi": ["पहली बात", "दूसरी बात", "तीसरी बात"]}
LEVEL = {"act": "Act on this", "watch": "Keep an eye on it", "good": "Going well"}
ICON = {"F1": "📉", "O1": "🔌", "O7": "🔌", "O2": "📦", "D1": "🏷️", "D2": "🏷️", "A1": "📣", "A3": "📣", "O6": "❌", "O4": "⏱️", "F6": "🧾", "R1": "⭐", "P1": "🖼️"}


def _find(request, token: str) -> Consultation:
    c = Consultation.objects.filter(token=token).select_related("client").first()
    if c is None:
        raise Http404
    if c.status != "sent" and not (request.user.is_authenticated and request.user.is_staff):
        raise Http404  # previews are for staff
    return c


def _headers(resp):
    resp["Cache-Control"] = "private, no-store"
    resp["X-Robots-Tag"] = "noindex, nofollow"
    resp["Referrer-Policy"] = "no-referrer"
    return resp


# ---------- the voice note ----------

def script(c: Consultation, lang: str) -> str:
    """What the voice note says: the greeting, yesterday's sales, then each top finding and what to do."""
    top = [f for f in c.findings if f.get("top")]
    if lang == "hi":
        out = ["Codeonto की ओर से नमस्कार।", c.header_hi or c.header]
        out += (c.funnel or {}).get("hi", [])
        if (c.funnel or {}).get("leaks"):
            out.append(c.funnel["leaks"][0]["hi"])
        if c.plan:
            out.append(c.plan.get("hi", ""))
        elif not top and not (c.funnel or {}).get("leaks"):
            out.append("बंद रहने, बिक्री वाली चीज़ खत्म होने या फोटो की कोई दिक्कत नहीं मिली।")
        for i, f in enumerate(top):
            also = f" यही बात {f['more']} और आउटलेट पर भी है।" if f.get("more") else ""
            out.append(f"{ORDINAL['hi'][i]}: {f['where']}, {f['platform'].title()} पर। {f['hi_problem'] or f['problem']}{also} {f['hi_when']}: {f['hi_action'] or f['action']}")
        out.append("बस इतना ही। कोई सवाल हो तो WhatsApp पर पूछें।")
    else:
        out = ["Greetings from Codeonto.", c.header]
        out += (c.funnel or {}).get("voice", [])
        if (c.funnel or {}).get("leaks"):
            first = c.funnel["leaks"][0]
            out.append("Where customers are lost: " + first["line"] + " " + " ".join(first["evidence"]))
        if c.plan:
            out.append(f"{c.plan['title']}. " + " ".join(c.plan["lines"]))
        elif not top and not (c.funnel or {}).get("leaks"):
            out.append("No outages, sold-out best sellers or missing menu photos to flag.")
        for i, f in enumerate(top):
            also = f" The same is happening at {f['more']} more outlet{'s' if f['more'] > 1 else ''}." if f.get("more") else ""
            out.append(f"{ORDINAL['en'][i]}: {f['where']}, on {f['platform'].title()}. {f['problem']}{also} {f['when']}: {f['action']}")
        out.append("That is all for today. Reply on WhatsApp with any question.")
    return speakable(" ".join(out), lang)


def speakable(text: str, lang: str) -> str:
    """Write amounts the way they are said: ₹1.84 L -> 1.84 lakh rupees."""
    lakh = "लाख रुपये" if lang == "hi" else "lakh rupees"
    text = re.sub(r"₹([\d.]+) L\b", rf"\1 {lakh}", text)
    return re.sub(r"₹([\d,]+)", r"\1 rupees" if lang == "en" else r"\1 रुपये", text)


def _gemini_tts(text: str, lang: str) -> tuple[bytes, int]:
    """(16-bit mono PCM, sample rate) from Gemini's speech models."""
    key = settings.GEMINI_API_KEY
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    style = "Read this aloud in Hindi, slowly, clearly and warmly:" if lang == "hi" else "Read this aloud in Indian English, slowly, clearly and warmly:"
    body = {"contents": [{"parts": [{"text": f"{style}\n{text}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": settings.CONSULT_TTS_VOICE}}}}}
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{settings.CONSULT_TTS_MODEL}:generateContent",
                      params={"key": key}, json=body, timeout=90)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini speech HTTP {r.status_code}: {r.text[:200]}")
    part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    rate = re.search(r"rate=(\d+)", part.get("mimeType", ""))
    return base64.b64decode(part["data"]), int(rate.group(1)) if rate else 24000


def speak(text: str, lang: str) -> tuple[bytes, int]:
    if settings.CONSULT_TTS == "gemini":
        return _gemini_tts(text, lang)
    raise RuntimeError("Voice notes are switched off (CONSULT_TTS)")


def audio_path(c: Consultation, lang: str) -> Path:
    return Path(settings.CONSULT_AUDIO_DIR) / f"{c.token}-{lang}.wav"


@require_GET
def audio(request, token: str, lang: str):
    """The voice note, made on the first play and kept until the link expires."""
    if lang not in ("en", "hi"):
        raise Http404
    c = _find(request, token)
    if not service.is_live(c):
        return _headers(JsonResponse({"detail": "This link has expired"}, status=410))
    path = audio_path(c, lang)
    if not path.exists():
        try:
            pcm, rate = speak(script(c, lang), lang)
        except Exception:  # noqa: BLE001  the page works without voice
            log.exception("voice note failed for consultation %s (%s)", c.id, lang)
            return _headers(JsonResponse({"detail": "Voice isn't available right now"}, status=503))
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm)
        tmp.replace(path)
    return _headers(FileResponse(open(path, "rb"), content_type="audio/wav"))


@require_GET
def pdf(request, token: str):
    """The same consultation as a PDF, for the owner to keep or forward; works as long as the page does."""
    from .pdf import build_consult_pdf

    c = _find(request, token)
    if not service.is_live(c):
        return _expired()
    resp = HttpResponse(build_consult_pdf(c), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="SocialSpork-consultation-{c.day:%Y-%m-%d}.pdf"'
    return _headers(resp)


# ---------- the page ----------

def _wa(text: str) -> str:
    num = "".join(ch for ch in (settings.WHATSAPP_BUSINESS_NUMBER or "") if ch.isdigit())
    return f"https://wa.me/{num}?text={requests.utils.quote(text)}" if num else ""


def _card(f: dict, top: bool) -> str:
    also = f" The same at {f['more']} more outlet{'s' if f['more'] > 1 else ''}." if f.get("more") else ""
    money = '<span class="money">about %s at stake</span>' % rules.rs(f["rupees"]) if f.get("rupees") else ""
    return f"""<div class="card {f['level']}{'' if top else ' small'}">
  <div class="mark" title="{escape(LEVEL.get(f['level'], ''))}">{ICON.get(f['rule'], '•')}</div>
  <div class="body"><div class="where">{escape(f['where'])} <span class="app">{escape(f['platform'].title())}</span>{money}</div>
    <p>{escape(f['problem'])}{escape(also)}</p>
    <p class="do"><b>{escape(f['when'])}:</b> {escape(f['action'][0].upper() + f['action'][1:])}</p></div></div>"""


def _funnel(f: dict) -> str:
    if not f or not f.get("lines"):
        return ""
    lines = "".join("<p>%s</p>" % escape(x) for x in f["lines"])
    note = '<p class="muted">%s</p>' % escape(f["note"]) if f.get("note") else ""
    out = '<h2>Your customers, last 4 weeks</h2><div class="card good"><div class="mark">🔻</div><div class="body">%s%s</div></div>' % (lines, note)
    if f.get("leaks"):
        cards = "".join('<div class="card"><div class="mark">📉</div><div class="body"><div class="where">%s</div>%s</div></div>' % (
            escape(x["line"]), "".join("<p>%s</p>" % escape(e) for e in x["evidence"]) or '<p class="muted">Nothing in our checks explains it yet: we can see where, not why.</p>')
            for x in f["leaks"])
        out += "<h2>Where customers are lost</h2>" + cards
    return out


def _plan(plan: dict) -> str:
    if not plan:
        return ""
    lines = "".join("<p>%s</p>" % escape(x) for x in plan["lines"])
    return '<h2>Your plan</h2><div class="card watch"><div class="mark">🎯</div><div class="body"><div class="where">%s</div>%s</div></div>' % (escape(plan["title"]), lines)


def _shell(title: str, body: str) -> str:
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{escape(title)}</title><style>
*{{box-sizing:border-box}}body{{margin:0;font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Noto Sans","Noto Sans Devanagari",sans-serif;background:#f4f6f8;color:#1b2430}}
main{{max-width:560px;margin:0 auto;padding:16px}}header{{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px}}
.brand{{font-weight:700;color:#1d6b4f}}.muted{{color:#6b7684;font-size:14px}}h1{{font-size:20px;margin:4px 0 2px}}
.listen{{background:#fff;border-radius:16px;padding:16px;margin:12px 0;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.play{{display:flex;gap:10px;flex-wrap:wrap;margin-top:10px}}.play button{{flex:1;min-width:130px;font-size:18px;font-weight:600;padding:16px;border-radius:12px;border:0;background:#1d6b4f;color:#fff}}
.play button.alt{{background:#e7f1ec;color:#1d6b4f}}.play button:disabled{{opacity:.6}}audio{{width:100%;margin-top:10px;display:none}}
.card{{display:flex;gap:12px;background:#fff;border-radius:16px;padding:14px;margin:10px 0;border-left:8px solid #d64545;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
.card.watch{{border-left-color:#e0a400}}.card.good{{border-left-color:#2e9e5b}}.card.small{{font-size:14px;padding:10px 12px}}
.mark{{font-size:28px;line-height:1}}.card.small .mark{{font-size:20px}}.where{{font-weight:700}}.app{{font-weight:400;color:#6b7684;font-size:13px;margin-left:4px}}
.money{{display:block;font-weight:700;color:#b42323;font-size:15px}}.card.watch .money{{color:#8a6400}}.card.good .money{{color:#1f7a45}}
.card p{{margin:6px 0 0}}.do{{background:#f4f6f8;border-radius:10px;padding:8px 10px}}h2{{font-size:16px;margin:22px 0 4px}}
.actions{{display:flex;gap:10px;margin:18px 0}}.actions a{{flex:1;text-align:center;padding:14px;border-radius:12px;background:#fff;border:2px solid #1d6b4f;color:#1d6b4f;font-weight:600;text-decoration:none}}
details summary{{cursor:pointer;color:#1d6b4f;font-weight:600;margin:14px 0}}.advice{{font-size:14px;background:#fff;border-radius:12px;padding:10px 12px;margin:8px 0}}
.ok{{color:#1f7a45;font-weight:700}}.no{{color:#b42323;font-weight:700}}footer{{margin:24px 0 8px;font-size:13px;color:#6b7684;text-align:center}}
</style></head><body><main>{body}</main></body></html>"""


NOTHING = """<div class="card good"><div class="mark">✅</div><div class="body"><div class="where">Nothing to flag</div>
<p>No outages, sold-out best sellers or missing menu photos.</p></div></div>"""


def _expired() -> HttpResponse:
    body = """<header><span class="brand">Codeonto</span></header><div class="listen"><h1>This link has expired</h1>
<p class="muted">Links work for 7 days. Your latest update is in your newest WhatsApp message.</p></div>"""
    return _headers(HttpResponse(_shell("Link expired · Codeonto", body), status=410))


@require_GET
def page(request, token: str):
    c = _find(request, token)
    if not service.is_live(c):
        return _expired()
    setting = ConsultSetting.objects.filter(client=c.client).first()
    first = setting.voice if setting else "en"
    langs = [("en", "▶ Listen in English"), ("hi", "▶ हिंदी में सुनें")]
    if first == "hi":
        langs.reverse()
    top = [f for f in c.findings if f.get("top")]
    earlier = service.earlier_advice(c.client, c.day)
    ask, call = _wa("I have a question about my Codeonto update."), _wa("Please call me about my Codeonto update.")
    until = service.expires_at(c).astimezone(IST)
    preview = "" if c.status == "sent" else '<p class="muted"><b>Preview:</b> not sent to the owner. Only staff can open it.</p>'
    buttons = "".join('<button class="%s" data-lang="%s">%s</button>' % ("" if i == 0 else "alt", k, v) for i, (k, v) in enumerate(langs))
    cards = "".join(_card(f, True) for f in top)
    if c.plan and cards:
        cards = "<h2>Also today</h2>" + cards
    cards = cards or ("" if c.plan else NOTHING)
    missing = '<p class="muted">Some figures were not in yet: %s.</p>' % escape(c.missing) if c.missing else ""
    links = "".join('<a href="%s">%s</a>' % (escape(u), t) for u, t in ((ask, "💬 Ask a question"), (call, "📞 Call me"), (f"/c/{c.token}/pdf", "⬇ Save as PDF")) if u)
    links = '<div class="actions">%s</div>' % links if links else ""
    results = "".join('<div class="advice"><span class="%s">%s</span> · %s: %s <span class="muted">%s</span></div>' % (
        {"worked": "ok", "not_yet": "no"}.get(a.result, ""), escape(dict(a.RESULT).get(a.result, "")), escape(a.outlet.area or a.outlet.outlet_name),
        escape(a.action[0].upper() + a.action[1:]), escape(a.result_text)) for a in earlier)
    results = "<h2>Earlier advice: did it work?</h2>" + results if results else ""
    body = f"""<header><span class="brand">Codeonto</span><span class="muted">{escape(c.client.name)}</span></header>{preview}
<h1>Greetings from Codeonto.</h1><p>{escape(c.header)}</p>
<div class="listen"><b>Listen to today's advice</b><div class="play">{buttons}</div>
<audio id="voice" controls preload="none"></audio><p class="muted" id="voiceMsg"></p></div>
{_funnel(c.funnel)}{_plan(c.plan)}{cards}{missing}{links}{results}
<footer>Worked out from your Zomato and Swiggy figures. This page works until {until.day} {until:%b}, {until:%-I:%M %p}.</footer>
<script>
const audio = document.getElementById("voice"), msg = document.getElementById("voiceMsg");
document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", async () => {{
  document.querySelectorAll("[data-lang]").forEach((x) => (x.disabled = true));
  msg.textContent = "Getting the voice note ready…";
  try {{
    const r = await fetch(location.pathname.replace(/\\/$/, "") + "/audio/" + b.dataset.lang);
    if (!r.ok) throw new Error((await r.json().catch(() => ({{}}))).detail || "Voice isn't available right now");
    audio.src = URL.createObjectURL(await r.blob()); audio.style.display = "block"; msg.textContent = ""; await audio.play();
  }} catch (e) {{ msg.textContent = e.message + ". You can read everything below."; }}
  document.querySelectorAll("[data-lang]").forEach((x) => (x.disabled = false));
}}));
</script>"""
    return _headers(HttpResponse(_shell(f"{c.client.name} · {service._day(c.day)} · Codeonto", body)))
