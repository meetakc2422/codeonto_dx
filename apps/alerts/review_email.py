"""The daily email's body: yesterday's reviews and complaints as an infographic. Built from tables and inline styles only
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


def _stars(d: dict) -> str:
    total = sum(d["stars"].values())
    if not total:
        return ""
    bar = "".join(f'<td width="{100 * n / total:.1f}%" style="background:{STAR_COLOR[s]};height:22px;font-size:11px;font-weight:700;color:#ffffff;text-align:center">'
                  f'{n if n / total >= 0.08 else "&nbsp;"}</td>' for s, n in d["stars"].items() if n)
    legend = "".join(f'<td style="font-size:12px;text-align:center;padding-top:8px;color:{NAVY}"><span style="color:{STAR_COLOR[s]}">■</span> {s}★ '
                     f'<b>{n}</b></td>' for s, n in d["stars"].items())
    body = (f'<table {TABLE} width="100%" style="border-radius:11px;overflow:hidden"><tr>{bar}</tr></table>'
            f'<table {TABLE} width="100%"><tr>{legend}</tr></table>')
    return _card(body, "Star ratings")


def _trend(d: dict) -> str:
    days, both = d["trend"][1:], d["has_complaints"]
    top = max([max(x["reviews"], x["complaints"]) for x in days] + [1])

    def column(v: int, color: str) -> str:
        h = max(2, round(80 * v / top))
        return (f'<td valign="bottom" style="padding:0 1px;text-align:center"><div style="font-size:10px;font-weight:700;color:{color}">{v or "&nbsp;"}</div>'
                f'<div style="width:13px;height:{h}px;line-height:{h}px;font-size:1px;background:{color if v else LINE};border-radius:3px 3px 0 0">&nbsp;</div></td>')

    cells, labels = [], []
    for i, x in enumerate(days):
        last = i == len(days) - 1
        bars = column(x["reviews"], BLUE) + (column(x["complaints"], RED) if both else "")
        cells.append(f'<td valign="bottom" align="center" style="border-bottom:1px solid {LINE};{"background:#f2f6fc;" if last else ""}"><table {TABLE}><tr>{bars}</tr></table></td>')
        labels.append(f'<td align="center" style="font-size:11px;padding-top:5px;color:{NAVY if last else GREY};font-weight:{700 if last else 400}">{x["day"]:%a}'
                      f'<div style="font-size:10px;color:{AMBER}">{f"{x['avg']:.1f}★" if x["avg"] is not None else "–"}</div></td>')
    note = f'<span style="color:{BLUE}">■</span> reviews' + (f' &nbsp; <span style="color:{RED}">■</span> complaints' if both else "") + ' &nbsp; <span style="color:#e8910c">★</span> average rating'
    return _card(f'<table {TABLE} width="100%" style="table-layout:fixed"><tr>{"".join(cells)}</tr><tr>{"".join(labels)}</tr></table>', "Last 7 days", note)


def _bars(title: str, items: list, color: str, empty: str, note: str = "") -> str:
    """items = [(label, count, extra)]"""
    if not items:
        return _card(f'<div style="font-size:13px;color:{GREY}">{empty}</div>', title)
    top = max(n for _, n, _ in items)
    rows = "".join(
        f'<tr><td width="34%" style="font-size:13px;padding:5px 8px 5px 0;color:{NAVY}">{e(label)}</td>'
        f'<td style="padding:5px 0"><table {TABLE} width="100%" style="background:#eef1f7;border-radius:6px"><tr>'
        f'<td width="{max(6, round(100 * n / top))}%" style="background:{color};height:12px;line-height:12px;font-size:1px;border-radius:6px">&nbsp;</td><td style="font-size:1px">&nbsp;</td></tr></table></td>'
        f'<td width="22%" style="font-size:13px;padding:5px 0 5px 8px;white-space:nowrap"><b>{n}</b>{extra}</td></tr>' for label, n, extra in items)
    return _card(f'<table {TABLE} width="100%">{rows}</table>', title, note)


def _scorecard(d: dict, limit: int) -> str:
    both = d["has_complaints"]
    head = lambda t, align="center": f'<td style="font-size:11px;color:{GREY};padding:0 4px 6px;text-align:{align}">{t}</td>'
    rows = "<tr>" + head("Outlet", "left") + head("Reviews") + head("Rating") + head("1–2★") + (head("Complaints") if both else "") + head("") + "</tr>"
    for o in d["scorecard"][:limit]:
        bad = o["low"] + o["complaints"]
        word, bg, fg = (("Act today", "#fde2e2", "#a01919") if bad >= 2 else ("Watch", "#ffefd2", "#8a5300")
                        if bad or (o["avg"] is not None and o["avg"] < 4) else ("Good", "#dff3e6", "#14663a"))
        cell = lambda v, color=NAVY: f'<td style="font-size:13px;padding:7px 4px;text-align:center;border-top:1px solid {LINE};color:{color}">{v}</td>'
        rows += (f'<tr><td style="font-size:13px;padding:7px 4px;border-top:1px solid {LINE};font-weight:700;color:{NAVY}">{e(o["name"])}</td>'
                 + cell(o["reviews"]) + cell(f"{o['avg']:.1f}★" if o["avg"] is not None else "–") + cell(o["low"], RED if o["low"] else GREY)
                 + (cell(o["complaints"], RED if o["complaints"] else GREY) if both else "")
                 + f'<td style="padding:7px 0;border-top:1px solid {LINE};text-align:right"><span style="background:{bg};color:{fg};font-size:11px;font-weight:700;'
                   f'padding:3px 9px;border-radius:20px;white-space:nowrap">{word}</span></td></tr>')
    more = len(d["scorecard"]) - limit
    tail = f'<div style="font-size:12px;color:{GREY};margin-top:6px">+{more} more outlets in the PDF</div>' if more > 0 else ""
    return _card(f'<table {TABLE} width="100%">{rows}</table>{tail}', "Outlet scorecard")


def _quote(meta: str, body: str, tag: str, tag_color: str) -> str:
    return (f'<div style="border-left:4px solid {RED};background:#fafbfd;border-radius:0 10px 10px 0;padding:9px 12px;margin:0 0 8px">'
            f'<div style="font-size:12px;color:{GREY}">{meta} &nbsp; <span style="color:{tag_color};font-weight:700">{tag}</span></div>'
            f'<div style="font-size:13px;color:{NAVY};margin-top:3px;white-space:pre-line">{body}</div></div>')


def _actions(d: dict) -> str:
    out = []
    reviews = "".join(_quote(f'<b style="color:{RED}">{a["stars"]}★</b> · {e(a["outlet"])} · {e(a["app"])} · {e(a["author"])}',
                             e(a["text"]) or "<i>Rating only, no text</i>", "replied" if a["replied"] else "not replied yet", GREEN if a["replied"] else RED)
                      for a in d["action"])
    if d["action_more"]:
        reviews += f'<div style="font-size:12px;color:{GREY}">…and {d["action_more"]} more on the Reviews page.</div>'
    if reviews:
        out.append(_card(reviews, "Low reviews"))
    cases = ""
    for c in d["cases"]:
        amount = f" · ₹{round(c['amount']):,}" if c["amount"] else ""
        tag = (f"answer by {c['expires']:%d %b %H:%M}" if c["open"] and c["expires"] else c["state"] or ("open" if c["open"] else "closed"))
        said = e(c["text"]) or e(c["items"]) or "<i>No details given</i>"
        cases += _quote(f'<b style="color:{NAVY}">{e(c["type"])}</b> · {e(c["outlet"])} · {e(c["app"])} #{e(c["order"])}{amount}', said, e(tag),
                        RED if c["open"] else GREEN)
    if d["cases_more"]:
        cases += f'<div style="font-size:12px;color:{GREY}">…and {d["cases_more"]} more on the Complaints page.</div>'
    if cases:
        out.append(_card(cases, "Complaints"))
    return "".join(out)


def _replies(d: dict) -> str:
    r = d.get("replies")
    if not r:
        return ""
    box = lambda big, small, color: (f'<td width="33%" style="text-align:center;padding:0 4px"><div style="font-size:26px;font-weight:800;color:{color}">{big}</div>'
                                     f'<div style="font-size:11px;color:{GREY}">{small}</div></td>')
    body = (f'<table {TABLE} width="100%"><tr>{box(r["sent"], "replies sent", GREEN)}'
            f'{box(r["low"], "to 1–2★ reviews", RED if r["low"] else GREY)}{box(r["open"], "still waiting", AMBER if r["open"] else GREY)}</tr></table>')
    notes = []
    if r["sent"]:
        notes.append(f"Typically replied {r['speed']} after the review.")
    if r["thanks"]:
        notes.append(f"{r['thanks']} of these {'is' if r['thanks'] == 1 else 'are'} Swiggy's ready-made thank-you to happy customers.")
    if notes:
        body += f'<div style="font-size:12px;color:{GREY};margin-top:10px">{" ".join(notes)}</div>'
    for x in r["examples"]:
        said = e(x["review"]) or "<i>Rating only, no text</i>"
        stars = f"{x['stars']}★ · " if x["stars"] is not None else ""
        body += (f'<div style="margin-top:10px;background:#fafbfd;border-radius:10px;padding:9px 12px">'
                 f'<div style="font-size:12px;color:{GREY}">{stars}{e(x["outlet"])} · {e(x["app"])}</div>'
                 f'<div style="font-size:13px;color:{NAVY};margin-top:3px">{said}</div>'
                 f'<div style="border-left:4px solid {GREEN};background:#ecf8f0;padding:7px 10px;margin-top:6px;font-size:13px;color:#14532d">'
                 f'<b>Our reply:</b> {e(x["reply"])}</div></div>')
    return _card(body, "Replies we sent for you", "posted yesterday by SocialSpork")


def html_body(d: dict, when: str, link: str, outlet_limit: int) -> str:
    title = "reviews and complaints" if d["has_complaints"] else "reviews"
    header = (f'<div style="background:{NAVY};border-radius:14px;padding:18px 18px 16px;margin:0 0 12px">'
              f'<div style="font-size:11px;letter-spacing:1px;color:#8fc3ec;font-weight:700">SOCIALSPORK DAILY</div>'
              f'<div style="font-size:23px;font-weight:800;color:#ffffff;margin-top:4px">{e(d["brand"])}</div>'
              f'<div style="font-size:13px;color:#c7d2e5">Yesterday\'s {title} · {when}</div></div>')
    topics = [(t["name"], t["count"], f' <span style="color:{RED};font-size:11px">{t["low"]} low</span>' if t["low"] else "") for t in d["topics"]]
    parts = [header, _verdict(d), _kpis(d), _replies(d), _stars(d), _trend(d)]
    if d["has_complaints"]:
        parts.append(_bars("What complaints are about", [(t["name"], t["count"], "") for t in d["complaint_types"]], RED, "No complaints yesterday."))
    parts += [_bars("What customers talked about", topics, BLUE, "No written reviews yesterday.", "mentions in written reviews"),
              _scorecard(d, outlet_limit), _actions(d),
              f'<div style="text-align:center;padding:4px 0 8px"><a href="{link}" style="display:inline-block;background:{BLUE};color:#ffffff;text-decoration:none;'
              f'padding:12px 26px;border-radius:10px;font-size:14px;font-weight:700">Open all reviews</a>'
              f'<div style="font-size:12px;color:{GREY};margin-top:10px">A printable copy is attached as a PDF.</div></div>']
    return (f'<div style="font-family:Arial,Helvetica,sans-serif;background:#eef1f7;padding:14px 8px;color:{NAVY}">'
            f'<div style="max-width:600px;margin:0 auto">{"".join(parts)}</div></div>')
