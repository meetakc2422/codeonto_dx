"""The dining slot alert as an email: table-only inline HTML, with the SocialSpork logo and a faint one behind (desktop
Outlook ignores the background), plus the same words as plain text."""

from html import escape

from django.core.mail import EmailMultiAlternatives

from .notify import _cfg


def _offer(text: str) -> str:
    return text.capitalize() if text.isupper() else text


def render(rows: list[dict], read_at) -> tuple[str, str, str]:
    """(subject, text, html). rows: {name, meal, offer, left, below}; read_at: when the slots were read (IST)."""
    site = _cfg("SITE_URL", "https://app.socialspork.com").rstrip("/")
    names = list(dict.fromkeys(r["name"] for r in rows))
    meals = list(dict.fromkeys(r["meal"] for r in rows))
    where = names[0] if len(names) == 1 else f"{len(names)} restaurants"
    title = f"{meals[0]} slots are running low" if len(meals) == 1 and meals[0] != "All Day" else "Slots are running low"
    if len(rows) == 1:
        r = rows[0]
        kind = "" if r["meal"] == "All Day" else f"{r['meal'].lower()} "
        subject = f"{r['left']} {kind}slot{'' if r['left'] == 1 else 's'} left today · {where}"
    else:
        subject = f"{title} · {where}"
    when = f"{read_at:%a} {read_at.day} {read_at:%b}, {read_at:%I:%M %p}".replace(", 0", ", ")

    text = "\n".join([f"Slots left today, as of {when}:", "",
                      *[f"{r['name']}: {r['meal']} {r['offer']}, {r['left']} left (alert limit: below {r['below']})" for r in rows], "",
                      "Please check and update your slots on Zomato.", f"{site}/#/dining"])

    boxes = "".join(
        '<tr><td style="padding:14px 22px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#fef2f2;border-radius:12px"><tr><td style="padding:18px 20px">'
        + (f'<div style="font-size:14px;font-weight:700;margin-bottom:8px">{escape(r["name"])}</div>' if len(names) > 1 else "")
        + f'<span style="font-size:52px;font-weight:800;color:#b91c1c;line-height:1">{r["left"]}</span>'
        f'<span style="font-size:16px;font-weight:600;color:#b91c1c">&nbsp;slot{"" if r["left"] == 1 else "s"} left</span>'
        f'<div style="font-size:15px;font-weight:600;margin-top:10px">{escape(r["meal"])} · {escape(_offer(r["offer"]))}</div>'
        f'<div style="font-size:13px;color:#6b7280;margin-top:2px">Your alert limit: below {r["below"]}</div>'
        "</td></tr></table></td></tr>" for r in rows)
    mark = escape(f"{site}/assets/email-watermark.png")
    html = (
        '<div style="background-color:#f3f4f6;padding:20px 12px;font-family:-apple-system,\'Segoe UI\',Roboto,Helvetica,Arial,sans-serif;color:#111827">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:440px;margin:0 auto;background-color:#ffffff;background-image:url(\'{mark}\');background-repeat:no-repeat;background-position:center 62%;background-size:360px;border-radius:14px">'
        '<tr><td style="padding:22px 22px 0">'
        f'<div style="font-size:13px;color:#6b7280"><img src="{escape(site)}/assets/logo-mark.png" width="22" alt="" style="vertical-align:-6px;margin-right:6px"><b style="color:#111827">SocialSpork</b> · {escape(when)}</div>'
        f'<div style="font-size:22px;font-weight:700;margin-top:14px;line-height:1.3">{escape(title)}</div>'
        f'<div style="font-size:14px;color:#6b7280;margin-top:4px">{escape(where)}</div></td></tr>'
        f"{boxes}"
        '<tr><td style="padding:18px 22px 0;font-size:14px;line-height:1.5">Check today\'s slots and add more on Zomato if you need them.</td></tr>'
        f'<tr><td style="padding:16px 22px 24px"><a href="{escape(site)}/#/dining" style="display:block;background-color:#111827;color:#ffffff;text-align:center;text-decoration:none;font-size:15px;font-weight:600;padding:13px;border-radius:10px">See slots &amp; offers</a></td></tr>'
        "</table>"
        '<div style="font-size:11px;color:#9ca3af;text-align:center;margin-top:12px">Slot numbers are as read from District at the time above.</div></div>'
    )
    return subject, text, html


def send(to: str, subject: str, text: str, html: str) -> str | None:
    """None when sent, else the error."""
    try:
        msg = EmailMultiAlternatives(subject, text, None, [to])
        msg.attach_alternative(html, "text/html")
        msg.send()
    except Exception as e:  # noqa: BLE001  one address failing must not stop the rest
        return str(e) or e.__class__.__name__
    return None
