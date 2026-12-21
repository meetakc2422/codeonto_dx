"""The WhatsApp templates the daily consultation sends, one per number of findings (Meta refuses empty parameters), each with
a link button to the owner's page. `manage.py consult_templates` shows which exist; `--apply` submits the missing ones to Meta.

The wording here must match what service.build() puts in whatsapp_params: {{1}} is yesterday's sales line, {{2}} onwards one
line per finding, and the button's {{1}} is the page's token."""

import requests
from django.conf import settings

# Plain account-report wording, so Meta files every count as Utility: daily_consultation_0 to _2 said "see what to do" and
# "reply here with any question" and were moved to Marketing (dearer, capped per day, and an owner can switch them off).
INTRO = "Greetings from Codeonto. This is the daily account report for your restaurants on Zomato and Swiggy."
FLAGGED = "Flagged in your account data:"
OUTRO = "Open the report for the full figures and an audio summary in English or Hindi."
QUIET = "🟢 No items were flagged in your account data yesterday."
BUTTON = "View report"  # Meta allows 25 characters

SAMPLE_HEADER = "Yesterday (Mon 16 Nov): sales ₹60,300. A usual Monday: ₹84,000."
SAMPLE_LINES = ["🔴 Discounts too high at Khan Market (Zomato) and 4 more outlets",
                "🟡 Smaller average bill at Sector 59 (Zomato)",
                "🔴 Fewer orders at Vasant Vihar (Swiggy)"]


def body(count: int) -> str:
    lines = "\n".join(f"{{{{{i}}}}}" for i in range(2, count + 2))
    middle = f"{FLAGGED}\n{lines}" if count else QUIET
    return f"{INTRO}\n\n{{{{1}}}}\n\n{middle}\n\n{OUTRO}"


def render(params: list[str]) -> str:
    """The message as WhatsApp shows it, for the staff preview."""
    text = body(len(params) - 1)
    for i, v in enumerate(params, 1):
        text = text.replace(f"{{{{{i}}}}}", v)
    return f"{text}\n\n[ {BUTTON} ]"


def name(count: int) -> str:
    return f"{settings.WHATSAPP_TEMPLATE_CONSULT}_{count}"


def payload(count: int) -> dict:
    site = settings.SITE_URL.rstrip("/")
    return {"name": name(count), "category": "UTILITY", "language": settings.WHATSAPP_TEMPLATE_LANG,
            "components": [
                {"type": "BODY", "text": body(count), "example": {"body_text": [[SAMPLE_HEADER] + SAMPLE_LINES[:count]]}},
                {"type": "BUTTONS", "buttons": [{"type": "URL", "text": BUTTON, "url": f"{site}/c/{{{{1}}}}",
                                                 "example": [f"{site}/c/8f3k2xQz7LpA1bN4cD5eF6gH"]}]}]}


def _api(path: str) -> str:
    return f"{getattr(settings, 'WHATSAPP_API_BASE', None) or 'https://graph.facebook.com/v20.0'}/{path}"


def existing(waba: str, token: str) -> dict:
    """name -> status of every template in the account."""
    out, url, params = {}, _api(f"{waba}/message_templates"), {"fields": "name,status,language", "limit": 200}
    while url:
        r = requests.get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"Couldn't list templates (HTTP {r.status_code}): {r.text[:300]}")
        data = r.json()
        out |= {t["name"]: t["status"] for t in data.get("data", [])}
        url, params = (data.get("paging") or {}).get("next"), None
    return out


def submit(waba: str, token: str, count: int) -> str:
    r = requests.post(_api(f"{waba}/message_templates"), json=payload(count), headers={"Authorization": f"Bearer {token}"}, timeout=30)
    if r.status_code not in (200, 201):
        return f"FAILED (HTTP {r.status_code}): {r.text[:300]}"
    return f"submitted, status {r.json().get('status', '?')}, category {r.json().get('category', '?')}"
