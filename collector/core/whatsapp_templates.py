"""Create the WhatsApp message templates the alerts use, in this .env's Meta WhatsApp Business account.

    python -m core.whatsapp_templates            # show which templates exist and which would be created
    python -m core.whatsapp_templates --apply    # submit the missing ones to Meta for approval

Templates belong to one WhatsApp Business account, so every client with its own WhatsApp number needs its own copies.
The names and variable order match core/notify.py; a template that already exists is never changed.
Picture-card templates (image header) are not created here: they need a sample image uploaded first. Until they
exist, set WHATSAPP_IMAGE_CARDS=0 so alerts go out as text.

.env:
    WHATSAPP_BEARER_TOKEN           token with whatsapp_business_management (the one alerts already use)
    WHATSAPP_BUSINESS_ACCOUNT_ID    the WABA id: WhatsApp Manager -> Overview (not the phone number id); WHATSAPP_WABA_ID works too
    WHATSAPP_TEMPLATE_LANG          default en"""

import sys

import requests

from . import config as cfg
from .common import ConfigError, log, require_env, setup_logging

# name setting, default name, body, sample values ({{n}} in order; Meta needs one sample per variable)
TEMPLATES = [
    ("WHATSAPP_TEMPLATE_OOS", "zomato_item_oos_alert",
     "Stock alert for {{1}}: {{2}} item(s) are out of stock across {{3}} outlet(s) as of {{4}}.\n\n{{5}}\n\nOpen your dashboard for details.",
     ["Spice Route", "12", "2", "5:29 pm, 8 Nov", "Sector 63: Paneer Tikka, Dal Makhani"]),
    ("WHATSAPP_TEMPLATE_OOS_BACK", "zomato_item_recovery_alert",
     "Back in stock for {{1}}: {{2}} item(s) are available again across {{3}} outlet(s) as of {{4}}.\n\n{{5}}\n\nOpen your dashboard for details.",
     ["Spice Route", "5", "1", "6:10 pm, 8 Nov", "Sector 63: Paneer Tikka"]),
    ("WHATSAPP_TEMPLATE_OFFLINE", "zomato_outage_alert",
     "Outage alert for {{1}}: {{2}} outlet(s) went offline on Zomato at {{3}}.\n\n{{4}}\n\nPlease check the outlet or open your dashboard for details.",
     ["Spice Route", "1", "5:29 pm, 8 Nov", "Sector 63 (Noida)"]),
    # replaces zomato_recovery_alert ("Good news for ..."); set WHATSAPP_TEMPLATE_ONLINE to this name once Meta approves it
    ("WHATSAPP_TEMPLATE_ONLINE", "zomato_outage_resolved_alert",
     "Outage resolved for {{1}}: {{2}} outlet(s) are live on Zomato again as of {{3}}.\n\n{{4}}\n\nOpen your dashboard for details.",
     ["Spice Route", "1", "6:02 pm, 8 Nov", "Sector 63 (Noida), was offline 33 min"]),
    # Reports control page: each number gets its own brands. Replaces internal_sales_report (same variables, but it says "Excel" and
    # "internal"); set WHATSAPP_TEMPLATE_INTERNAL_SALES to this name on the web server once Meta approves it
    ("WHATSAPP_TEMPLATE_SALES_BY_BRAND", "sales_today_by_brand",
     "Sales so far today, {{1}}.\n\nZomato: {{2}}\n\nSwiggy: {{3}}\n\n{{4}}\n\nBrand-wise and outlet-wise PDF (link works for 7 days): {{5}}\n\nSent by Codeonto.",
     ["Spice Route, 21 Dec, 7:50 pm", "Rs 17.7 L, 3,878 orders, AOV Rs 456, 42 of 56 outlets trading", "Rs 54,619, 124 orders, AOV Rs 440, 24 of 50 outlets trading", "Zomato sales are before discounts, Swiggy are net sales.", "https://compass.codeonto.com/r/AbC123xyz"]),
    # Reports control page: dining slots left and booked, several times a day (apps/alerts/slot_report.py)
    ("WHATSAPP_TEMPLATE_DINING_REPORT", "dining_slots_update",
     "Dining slots update: {{1}}.\n\nLunch: {{2}}\n\nDinner: {{3}}\n\n{{4}}\n\nOutlet-wise PDF (link works for 7 days): {{5}}\n\nSent by Codeonto.",
     ["Spice Route, 24 Dec, 3:00 pm", "28 slots left, 12 booked, 2 outlets open", "46 slots left, 4 booked, 2 outlets open",
      "Sector 63: lunch 18 left, 2 booked; dinner 18 left, 2 booked", "https://compass.codeonto.com/r/AbC123xyz"]),
    # Menu & Discounts, Team alerts: what a menu check found, the three worst outlets and a PDF (apps/alerts/menu_report.py)
    ("WHATSAPP_TEMPLATE_MENU_CHECK", "menu_check_update",
     "Menu check update for {{1}}.\n\nProblems found: {{2}}\nWhat was lost: {{3}}\n\nMost affected outlets:\n• {{4}}\n• {{5}}\n• {{6}}\n\n"
     "Every dish is listed in this PDF (link works for 7 days): {{7}}\n\nPlease check these outlets in the partner app. Sent by Codeonto.",
     ["Spice Route, 28 Dec, 8:19 am", "Zomato, 31 problems at 2 outlets", "24 dishes not showing, 7 photos removed", "Spice Route, Sector 63, Noida: 24 dishes not showing",
      "Spice Route, Sector 18, Noida: 7 photos removed", "No other outlet is affected", "https://compass.codeonto.com/r/AbC123xyz"]),
    ("WHATSAPP_TEMPLATE_GENERIC", "restaurant_offline_alert",
     "Hello, this is an automated alert from your restaurant monitoring service. We noticed {{1}} for {{2}} "
     "at {{3}} on the {{4}} platform.\n\nHere are the details:\n{{5}}\n\n"
     "Please open your dashboard to review this alert and take action if needed. "
     "You will keep receiving these updates whenever something needs your attention.",
     ["Low reviews (3)", "Spice Route", "5:29 pm, 8 Nov", "Zomato", "Sector 63: 2 star review about late delivery"]),
]


def _api(path: str) -> str:
    return f"{cfg.text('WHATSAPP_API_BASE', 'https://graph.facebook.com/v20.0')}/{path}"


def existing(waba: str, token: str) -> dict:
    """name -> status of every template in the account."""
    out, url, params = {}, _api(f"{waba}/message_templates"), {"fields": "name,status,language", "limit": 200}
    while url:
        r = requests.get(url, params=params, headers={"Authorization": f"Bearer {token}"}, timeout=30)
        if r.status_code != 200:
            raise ConfigError(f"Couldn't list templates (HTTP {r.status_code}): {r.text[:300]}")
        data = r.json()
        out |= {t["name"]: f"{t['status']} ({t.get('language', '?')})" for t in data.get("data", [])}
        url, params = (data.get("paging") or {}).get("next"), None
    return out


def create(waba: str, token: str, name: str, body: str, sample: list[str], lang: str) -> str:
    payload = {"name": name, "category": "UTILITY", "language": lang,
               "components": [{"type": "BODY", "text": body, "example": {"body_text": [sample]}}]}
    r = requests.post(_api(f"{waba}/message_templates"), json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=30)
    if r.status_code not in (200, 201):
        return f"FAILED (HTTP {r.status_code}): {r.text[:300]}"
    return f"submitted, status {r.json().get('status', '?')}"


def main(apply: bool) -> int:
    setup_logging()
    import os
    if not os.getenv("WHATSAPP_BUSINESS_ACCOUNT_ID") and os.getenv("WHATSAPP_WABA_ID"):  # same id, shorter name
        os.environ["WHATSAPP_BUSINESS_ACCOUNT_ID"] = os.environ["WHATSAPP_WABA_ID"]
    try:
        env = require_env("WHATSAPP_BEARER_TOKEN", "WHATSAPP_BUSINESS_ACCOUNT_ID")
        have = existing(env["WHATSAPP_BUSINESS_ACCOUNT_ID"], env["WHATSAPP_BEARER_TOKEN"])
    except ConfigError as e:
        log.error("%s", e)
        return 2
    lang = cfg.text("WHATSAPP_TEMPLATE_LANG", "en")
    for setting, default, body, sample in TEMPLATES:
        name = cfg.text(setting, default)
        if name in have:
            log.info("%-28s already exists: %s", name, have[name])
        elif apply:
            log.info("%-28s %s", name, create(env["WHATSAPP_BUSINESS_ACCOUNT_ID"], env["WHATSAPP_BEARER_TOKEN"], name, body, sample, lang))
        else:
            log.info("%-28s missing: would create (run with --apply)", name)
    if apply:
        log.info("Meta reviews new templates, usually within minutes. Run this again to see their status (APPROVED / REJECTED).")
    return 0


if __name__ == "__main__":
    sys.exit(main("--apply" in sys.argv))
