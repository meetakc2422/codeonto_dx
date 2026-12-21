"""The daily email's body: yesterday's headline figures and the button to the full report. Built from tables and inline styles only
(no images, SVG or CSS classes), so the charts show in every mail app without anything to download or allow."""

from html import escape as e

NAVY, BLUE, GREEN, RED, AMBER, GREY, LINE = "#0f1a36", "#2f7fd6", "#16a34a", "#dc2626", "#e8910c", "#64748b", "#e5e9f2"
STAR_COLOR = {5: GREEN, 4: "#6cbf84", 3: AMBER, 2: "#f2735f", 1: RED}
TABLE = 'role="presentation" cellspacing="0" cellpadding="0" border="0"'


def _card(body: str, title: str = "", note: str = "") -> str:
    head = f'<div style="font-size:15px;font-weight:700;color:{NAVY}">{title}</div>' if title else ""
    sub = f'<div style="font-size:12px;color:{GREY};margin-top:2px">{note}</div>' if note else ""
    gap = '<div style="height:12px;line-height:12px">&nbsp;</div>' if title else ""
    return f'<div style="background:#ffffff;border:1px solid {LINE};border-radius:14px;padding:16px;margin:0 0 12px">{head}{sub}{gap}{body}</div>'


def _delta(now, before, good_when_up: bool) -> str:
    if now is None or before is None:
        return f'<span style="color:{GREY}">no figure for the day before</span>'
    diff = round(now - before, 2)
    if not diff:
        return f'<span style="color:{GREY}">same as the day before</span>'
    color = GREEN if (diff > 0) == good_when_up else RED
    return f'<span style="color:{color};font-weight:700">{"▲" if diff > 0 else "▼"} {abs(diff):g}</span><span style="color:{GREY}"> vs day before</span>'


def _kpi(label: str, value: str, color: str, tint: str, delta: str) -> str:
    return (f'<td width="50%" valign="top" style="padding:0 5px 10px"><div style="background:{tint};border-top:4px solid {color};border-radius:12px;padding:12px 14px">'
            f'<div style="font-size:11px;font-weight:700;letter-spacing:.6px;color:{GREY}">{label}</div>'
            f'<div style="font-size:34px;line-height:40px;font-weight:800;color:{color}">{value}</div>'
            f'<div style="font-size:11px">{delta}</div></div></td>')


def _kpis(d: dict) -> str:
    today, before = d["trend"][-1], d["trend"][-2]
    low_c = RED if d["low"] else GREEN
    cards = [_kpi("REVIEWS", str(d["count"]), BLUE, "#eef5fd", _delta(today["reviews"], before["reviews"], True)),
             _kpi("AVERAGE RATING", f"{d['avg']:.1f}★" if d["avg"] is not None else "–", AMBER, "#fff6e8", _delta(today["avg"], before["avg"], True)),
             _kpi("1–2★ REVIEWS", str(d["low"]), low_c, "#fdeeee" if d["low"] else "#ecf8f0", _delta(today["low"], before["low"], False))]
    if d["has_complaints"]:
        money = f' <span style="color:{GREY}">· ₹{d["refunds"]:,} refunds</span>' if d["refunds"] else ""
        cards.append(_kpi("COMPLAINTS", str(d["complaints"]), RED if d["complaints"] else GREEN, "#fdeeee" if d["complaints"] else "#ecf8f0",
                          _delta(today["complaints"], before["complaints"], False) + money))
    else:
        cards.append(_kpi("4–5★ REVIEWS", str(d["high"]), GREEN, "#ecf8f0", ""))
    return f'<table {TABLE} width="100%" style="margin:0 -5px"><tr>{cards[0]}{cards[1]}</tr><tr>{cards[2]}{cards[3]}</tr></table>'


def _apps(d: dict) -> str:
    """Reviews, rating, low ratings and complaints for each app (Zomato, Swiggy, ...), as a small table."""
    if not d.get("apps"):
        return ""
    both = d["has_complaints"]
    cell = 'style="padding:6px 4px;border-top:1px solid %s;font-size:13px;text-align:center"' % LINE
    head = "".join(f'<td style="padding:4px;font-size:11px;font-weight:700;letter-spacing:.4px;color:{GREY};text-align:center">{h}</td>'
                   for h in ["REVIEWS", "RATING", "1–2★"] + (["COMPLAINTS"] if both else []))
    rows = ""
    for a in d["apps"]:
        rating = "%.1f★" % a["avg"] if a["avg"] is not None else "–"
        cells = [a["count"], rating, a["low"]] + ([a["complaints"]] if both else [])
        rows += ('<tr><td style="padding:6px 4px;border-top:1px solid %s;font-size:13px;font-weight:700">%s</td>' % (LINE, e(a["name"]))
                 + "".join("<td %s>%s</td>" % (cell, c) for c in cells) + "</tr>")
    return _card(f'<table {TABLE} width="100%"><tr><td></td>{head}</tr>{rows}</table>', "By app")


def _week(d: dict) -> str:
    """The week's praise and complaints in two short lines."""
    w = d.get("week") or {}
    lines = []
    qs = w.get("quotes") or {}
    if qs.get("safety"):
        q = qs["safety"][0]
        lines.append(f'<div style="background:#fdecec;border-left:4px solid {RED};padding:8px 10px;margin:0 0 8px;font-size:13px;line-height:19px"><b style="color:{RED}">Food safety, {w.get("safety_count", len(qs["safety"]))} in 7 days:</b> '
                     f'“{e(q["text"])}” <span style="color:{GREY}">· {e(q["outlet"])} · {e(q["app"])} · {e(q["day"])}</span>'
                     + (f' <span style="color:{GREY}">(+{w.get("safety_count", len(qs["safety"])) - 1} more in the report)</span>' if w.get("safety_count", 1) > 1 else "") + "</div>")
    if w.get("small"):
        for key, label, color in (("praised", "Praised", GREEN), ("complained", "Complained about", RED)):
            for q in (qs.get(key) or [])[:2]:
                lines.append(f'<div style="font-size:13px;line-height:20px;margin:0 0 4px"><b style="color:{color}">{label}:</b> “{e(q["text"][:110])}” <span style="color:{GREY}">· {e(q["outlet"])} · {e(q["app"])}</span></div>')
        if w.get("complaint_types"):
            lines.append(f'<div style="font-size:13px;line-height:20px"><b style="color:{RED}">Complaints raised:</b> ' + ", ".join(f'{e(x["name"])} ({x["count"]})' for x in w["complaint_types"][:4]) + "</div>")
        return _card("".join(lines), "What customers said, last 7 days", f'{w["reviews"]} reviews') if lines else ""
    if w.get("praised"):
        lines.append(f'<div style="font-size:13px;line-height:20px"><b style="color:{GREEN}">Praised:</b> ' + ", ".join(f'{e(x["name"])} ({x["count"]})' for x in w["praised"][:4]) + "</div>")
    if w.get("criticised"):
        lines.append(f'<div style="font-size:13px;line-height:20px"><b style="color:{RED}">Complained about:</b> ' + ", ".join(f'{e(x["name"])} ({x["count"]})' for x in w["criticised"][:4]) + "</div>")
    if w.get("complaint_types"):
        lines.append(f'<div style="font-size:13px;line-height:20px"><b style="color:{RED}">Complaints raised:</b> ' + ", ".join(f'{e(x["name"])} ({x["count"]})' for x in w["complaint_types"][:4]) + "</div>")
    return _card("".join(lines), "What customers said, last 7 days", f'{w["reviews"]} reviews') if lines else ""


def _verdict(d: dict) -> str:
    unanswered = d.get("low_unreplied", 0)
    parts = []
    if d["low"]:
        parts.append(f"{d['low']} low rating{'s' if d['low'] != 1 else ''}" + (f" ({unanswered} not replied)" if unanswered else ""))
    if d["complaints"]:
        parts.append(f"{d['complaints']} complaint{'s' if d['complaints'] != 1 else ''}")
    if not parts:
        text, bg, fg = "✅ A clean day: nothing needs your attention.", "#ecf8f0", "#14663a"
    else:
        text, bg, fg = "⚠️ Needs you today: " + " and ".join(parts), "#fdeeee", "#9f1d1d"
    return f'<div style="background:{bg};color:{fg};border-radius:12px;padding:12px 16px;margin:0 0 12px;font-size:14px;font-weight:700">{text}</div>'


def html_body(d: dict, when: str, link: str) -> str:
    """Deliberately short: the headline figures, what is inside, and one button. The charts, complaints and replies are in the
    report behind the button, which is what tells us who read it."""
    title = "reviews and complaints" if d["has_complaints"] else "reviews"
    header = (f'<div style="background:{NAVY};border-radius:14px;padding:18px 18px 16px;margin:0 0 12px">'
              f'<div style="font-size:11px;letter-spacing:1px;color:#8fc3ec;font-weight:700">SOCIALSPORK DAILY</div>'
              f'<div style="font-size:23px;font-weight:800;color:#ffffff;margin-top:4px">{e(d["brand"])}</div>'
              f'<div style="font-size:13px;color:#c7d2e5">Yesterday\'s {title} · {when}</div></div>')
    inside = ["star ratings and 7-day trend", "outlet scorecard"]
    if d["action"]:
        inside.append("the low reviews")
    if d["complaints"]:
        inside.append("each complaint")
    if d.get("open_count"):
        inside.append(f"<b>{d['open_count']} complaint{'' if d['open_count'] == 1 else 's'} still open</b> from the last 7 days")
    ours = d.get("replies")
    if ours and ours["sent"]:
        inside.insert(0, f"<b>{ours['sent']} repl{'y' if ours['sent'] == 1 else 'ies'} we sent for you</b>")
    button = (f'<div style="text-align:center;padding:6px 0 4px"><a href="{e(link)}" style="display:inline-block;background:{BLUE};color:#ffffff;text-decoration:none;'
              f'padding:15px 34px;border-radius:10px;font-size:16px;font-weight:700">View full report →</a>'
              f'<div style="font-size:12px;color:{GREY};margin-top:12px;line-height:18px">Inside: {", ".join(inside)}.</div></div>')
    return (f'<div style="font-family:Arial,Helvetica,sans-serif;background:#eef1f7;padding:14px 8px;color:{NAVY}">'
            f'<div style="max-width:600px;margin:0 auto">{header}{_verdict(d)}{_kpis(d)}{_apps(d)}{_week(d)}{_card(button)}</div></div>')
