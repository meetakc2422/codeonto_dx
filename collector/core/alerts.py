"""Email / WhatsApp alerts. Recipients come from the alert_recipients table (set in admin per client);
credentials come from collector/.env only. A channel with no credentials is skipped with a log line.

    EMAIL_HOST, EMAIL_PORT (465 = SSL), EMAIL_HOST_USER, EMAIL_HOST_PASSWORD
    WHATSAPP_PHONE_NUMBER_ID, WHATSAPP_BEARER_TOKEN, WHATSAPP_OOS_TEMPLATE (approved Meta template, 4 body params)
    ALERT_OPS_EMAILS   comma separated: who hears about collector problems (expired session, rate limit)
"""

import html
import os
import smtplib
import time
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from . import config as cfg, db
from .common import log, recent_log

_incident_sent: dict[str, float] = {}
incident_calls = 0  # run.py checks this to avoid a second, generic mail when a job already raised its own
INCIDENT_COOLDOWN_SEC = cfg.integer("INCIDENT_COOLDOWN_SEC", 3600)


def _recipients(client_id: int, channel: str) -> list[str]:
    with db.transaction() as cur:
        cur.execute("""SELECT address FROM alert_recipients
                       WHERE client_id = %s AND channel = %s AND is_active AND stock_out_alerts""", (client_id, channel))
        return [r["address"] for r in cur.fetchall()]


def send_email(to: list[str], subject: str, body_html: str) -> bool:
    host, user, password = os.getenv("EMAIL_HOST"), os.getenv("EMAIL_HOST_USER"), os.getenv("EMAIL_HOST_PASSWORD")
    if not (to and host and user and password):
        log.info("Email not sent (%s): %s", "no recipients" if not to else "EMAIL_* not set in .env", subject)
        return False
    msg = MIMEMultipart("alternative")
    sender = os.getenv("EMAIL_FROM") or (user if "@" in user else "")  # with Amazon SES the SMTP user is an access key, not an address
    if not sender:
        log.info("Email not sent: set EMAIL_FROM in .env (the address mail comes from): %s", subject)
        return False
    msg["Subject"], msg["From"], msg["To"] = subject, sender, ", ".join(to)
    msg.attach(MIMEText(body_html, "html"))
    try:
        port = int(os.getenv("EMAIL_PORT", "465"))
        smtp = smtplib.SMTP_SSL(host, port, timeout=cfg.integer("EMAIL_TIMEOUT_SEC", 20)) if port == 465 else smtplib.SMTP(host, port, timeout=cfg.integer("EMAIL_TIMEOUT_SEC", 20))
        with smtp as s:
            if port != 465:
                s.starttls()
            s.login(user, password)
            s.sendmail(sender, to, msg.as_string())
        log.info("Email sent to %s: %s", ", ".join(to), subject)
        return True
    except Exception as e:  # an alert failing must never stop the collector
        log.error("Email failed (%s): %s", subject, e)
        return False


def team_numbers() -> list[dict]:
    """[{phone, brands}]: brands is the set of brand ids a number hears about (the ones picked, plus its team's as the Clients page has
    them now), or None for every brand."""
    with db.transaction() as cur:
        cur.execute("""SELECT t.id, t.phone, t.all_brands, b.brand_id FROM team_alert_numbers t
                       LEFT JOIN team_alert_numbers_brands b ON b.teamnumber_id = t.id
                       UNION SELECT t.id, t.phone, t.all_brands, b.id FROM team_alert_numbers t JOIN clients c ON c.team = t.team AND t.team <> ''
                       JOIN brands b ON b.client_id = c.id WHERE c.is_active AND NOT c.is_demo AND b.is_active ORDER BY 1""")
        out: dict = {}
        for r in cur.fetchall():
            brands = out.setdefault(r["phone"], None if r["all_brands"] else set())
            if brands is not None and r["brand_id"] is not None:
                brands.add(r["brand_id"])
    return [{"phone": p, "brands": b} for p, b in out.items()]


def outlet_brands(outlet_ids: set[int]) -> dict[int, int]:
    with db.transaction() as cur:
        cur.execute("SELECT id, brand_id FROM brand_outlets WHERE id = ANY(%s)", (list(outlet_ids),))
        return {r["id"]: r["brand_id"] for r in cur.fetchall()}


def ops_whatsapp(title: str, platform: str, lines: list[tuple[int, str]]) -> None:
    """The team's own WhatsApp copy of a menu or discount alert. lines = (outlet_id, what happened). Each number saved on the site
    (Menu & Discounts, Team alerts) gets the lines of its brands; with no number saved it is email only. Uses the approved general
    alert template: title, who, when, app, details. Never raises."""
    from datetime import datetime, timedelta, timezone

    if not lines:
        return
    try:
        from .notify import _fit, _whatsapp

        numbers = team_numbers()
        if not numbers:
            return
        brand_of = outlet_brands({outlet_id for outlet_id, _ in lines}) if any(n["brands"] is not None for n in numbers) else {}
        when = datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime("%d %b %I:%M %p")
        template = cfg.text("WHATSAPP_TEMPLATE_OPS", cfg.text("WHATSAPP_TEMPLATE_GENERIC", "restaurant_offline_alert"))
        for n in numbers:
            mine = [text for outlet_id, text in lines if n["brands"] is None or brand_of.get(outlet_id) in n["brands"]]
            if not mine:
                continue
            params = [f"{title} ({len(mine)})", "Codeonto team", when, platform, _fit(mine, cfg.integer("WHATSAPP_GENERIC_DETAILS_MAX", 420))]
            error = _whatsapp(n["phone"], template, params)
            if error:
                log.warning("WhatsApp to ...%s not sent: %s", n["phone"][-4:], error)
            else:
                log.info("WhatsApp sent to ...%s: %s", n["phone"][-4:], title)
    except Exception as e:  # noqa: BLE001  the email has gone already; this must not stop the job
        log.warning("team WhatsApp failed: %s", e)


def send_whatsapp(phone: str, brand: str, count: str, when: str, details: str) -> bool:
    import requests

    pid, token, template = os.getenv("WHATSAPP_PHONE_NUMBER_ID"), os.getenv("WHATSAPP_BEARER_TOKEN"), os.getenv("WHATSAPP_OOS_TEMPLATE")
    if not (pid and token and template):
        log.info("WhatsApp not sent: WHATSAPP_* not set in .env")
        return False
    params = [brand[:60], count[:30], when[:30], details.replace("\n", "  |  ").strip()[:980]]
    try:
        r = requests.post(f"{cfg.text('WHATSAPP_API_BASE', 'https://graph.facebook.com/v20.0')}/{pid}/messages", timeout=cfg.integer("WHATSAPP_TIMEOUT_SEC", 12),
                          headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                          json={"messaging_product": "whatsapp", "to": phone, "type": "template",
                                "template": {"name": template, "language": {"code": cfg.text("WHATSAPP_TEMPLATE_LANG", "en")},
                                             "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]}})
        if r.status_code != 200:
            log.warning("WhatsApp to %s failed: %s", phone, r.text[:300])
            return False
        return True
    except Exception as e:
        log.error("WhatsApp to %s failed: %s", phone, e)
        return False


def _table(rows: list[tuple], head: tuple, colour: str) -> str:
    th = "".join(f'<th style="text-align:left;padding:8px 10px;background:#f6f8fa;border:1px solid #d0d7de">{h}</th>' for h in head)
    body = "".join("<tr>" + "".join(f'<td style="padding:8px 10px;border:1px solid #d0d7de">{html.escape(str(c))}</td>' for c in r) + "</tr>" for r in rows)
    return f'<table style="border-collapse:collapse;font-size:13px;width:100%"><tr>{th}</tr>{body}</table>'


def stock_out_alert(client_id: int, client_name: str, new_items: list[dict], restored: list[dict]) -> None:
    """new_items: outlet, item_name, category, mealtime, back_at.  restored: outlet, item_name, downtime_minutes."""
    if not (new_items or restored):
        return
    when = time.strftime("%I:%M %p, %d %b %Y")
    parts = []
    if new_items:
        parts.append(f'<h3 style="color:#c9302c">{len(new_items)} item(s) out of stock</h3>' + _table(
            [(i["outlet"], i["item_name"], i["category"], i["mealtime"], i["back_at"] or "—") for i in new_items],
            ("Outlet", "Item", "Category", "Mealtime", "Back on"), "#c9302c"))
    if restored:
        parts.append(f'<h3 style="color:#12a150">{len(restored)} item(s) back in stock</h3>' + _table(
            [(i["outlet"], i["item_name"], f'{i["downtime_minutes"]} min') for i in restored],
            ("Outlet", "Item", "Was out for"), "#12a150"))
    page = (f'<div style="font-family:Arial,sans-serif;max-width:900px"><h2>Stock-out update · {html.escape(client_name)}</h2>'
            f'<p style="color:#57606a">{when}</p>{"".join(parts)}</div>')
    send_email(_recipients(client_id, "email"), f"[{client_name}] {len(new_items)} out of stock, {len(restored)} back", page)

    if new_items:
        by_outlet: dict[str, list[str]] = {}
        for i in new_items:
            by_outlet.setdefault(i["outlet"], []).append(i["item_name"])
        details = "  |  ".join(f'{o}: {", ".join(n[:3])}{f" +{len(n) - 3} more" if len(n) > 3 else ""}' for o, n in by_outlet.items())
        for phone in _recipients(client_id, "whatsapp"):
            send_whatsapp(phone, f"{client_name} (OOS)", f"{len(new_items)} items across {len(by_outlet)}", when, details)


def incident(kind: str, message: str, action: str = "") -> None:
    """Tell the ops team a collector is stuck. Same kind is sent at most once an hour."""
    global incident_calls
    incident_calls += 1  # counted even when the cooldown skips the mail: ops already heard about it this hour
    now = time.time()
    if now - _incident_sent.get(kind, 0) < INCIDENT_COOLDOWN_SEC:
        return
    _incident_sent[kind] = now
    to = [e.strip() for e in os.getenv("ALERT_OPS_EMAILS", "").split(",") if e.strip()]
    import socket

    lines = recent_log()
    log_html = (f'<h3 style="margin-top:20px">Log (last lines of this job)</h3>'
                f'<pre style="background:#f5f6f8;padding:10px;font-size:12px;white-space:pre-wrap">{html.escape(lines)}</pre>') if lines else ""
    send_email(to, f"[Codeonto collector] {kind}",
               f'<div style="font-family:Arial,sans-serif"><h2 style="color:#c9302c">{html.escape(kind)}</h2>'
               f"<p>{html.escape(message)}</p><p><b>What to do:</b> {html.escape(action)}</p>"
               f'<p style="color:#667085">Server: {html.escape(socket.gethostname())} · {time.strftime("%d %b %Y %H:%M")}</p>{log_html}</div>')
