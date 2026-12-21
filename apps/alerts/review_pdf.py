"""Yesterday's reviews and complaints as an infographic PDF (A4 portrait), attached to the daily review email. Takes the
figures review_report.build() collects; draws them, adds nothing of its own."""

import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.metrics.report_pdf import BLUE, F, FB, FS, GREEN, GREY, NAVY, RED, RUPEE, indian

AMBER = colors.HexColor("#E8910C")
CARD, LINE = colors.HexColor("#F5F7FB"), colors.HexColor("#E3E8F0")
RED_BG, AMBER_BG, GREEN_BG = colors.HexColor("#FDECEC"), colors.HexColor("#FFF4E0"), colors.HexColor("#E8F7EE")
STAR_COLOR = {5: GREEN, 4: colors.HexColor("#6CBF84"), 3: AMBER, 2: colors.HexColor("#F2735F"), 1: RED}
MARGIN = 10 * mm
W = A4[0] - 2 * MARGIN
GAP = 6


def _style(name, size, font=F, color=NAVY, lead=None, **kw):
    return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead or size * 1.3, textColor=color, **kw)


H = _style("h", 10, FB, spaceBefore=7, spaceAfter=3, keepWithNext=True)
BODY, SMALL = _style("b", 8.5), _style("s", 7.5, color=GREY)
HEAD = _style("th", 7.5, FS, colors.white)


def _text(d, x, y, s, size=8, font=F, color=NAVY, anchor="start"):
    d.add(String(x, y, s, fontName=font, fontSize=size, fillColor=color, textAnchor=anchor))


def _card(w, h, title=None, fill=CARD):
    d = Drawing(w, h)
    d.add(Rect(0, 0, w, h, rx=8, ry=8, fillColor=fill, strokeColor=LINE, strokeWidth=0.6))
    if title:
        _text(d, 10, h - 16, title, 9, FB)
    return d


def _delta(now, before, good_when_up: bool):
    """('▲ 2 vs day before', colour). Flat or unknown is grey."""
    if now is None or before is None:
        return "no figure for the day before", GREY
    diff = round(now - before, 2)
    if not diff:
        return "same as the day before", GREY
    shown = f"{abs(diff):g}"
    return f"{'▲' if diff > 0 else '▼'} {shown} vs day before", GREEN if (diff > 0) == good_when_up else RED


def _kpi(w, label, value, color, delta, week):
    d = _card(w, 56)
    _text(d, 9, 44, label, 7, FS, GREY)
    _text(d, 9, 25, value, 18, FB, color)
    _text(d, 9, 14, delta[0], 6.8, FS, delta[1])
    _text(d, 9, 5, week, 6.3, F, GREY)
    return d


def _kpis(data):
    trend = data["trend"]
    today, before, week = trend[-1], trend[-2], trend[:-1]
    per_day = lambda k: sum(x[k] for x in week) / len(week)
    avgs = [x["avg"] for x in week if x["avg"] is not None]
    cards = [("REVIEWS", str(data["count"]), NAVY, _delta(today["reviews"], before["reviews"], True), f"7-day avg {per_day('reviews'):.1f} a day"),
             ("AVERAGE RATING", f"{data['avg']:.1f} ★" if data["avg"] is not None else "–", BLUE, _delta(today["avg"], before["avg"], True),
              f"7-day avg {sum(avgs) / len(avgs):.1f}" if avgs else "no ratings in the last 7 days"),
             ("1–2★ REVIEWS", str(data["low"]), RED if data["low"] else GREEN, _delta(today["low"], before["low"], False), f"7-day avg {per_day('low'):.1f} a day")]
    if data["has_complaints"]:
        refunds = f" · {RUPEE}{indian(data['refunds'])} refunds" if data["refunds"] else ""
        cards.append(("COMPLAINTS", str(data["complaints"]), RED if data["complaints"] else GREEN, _delta(today["complaints"], before["complaints"], False),
                      f"7-day avg {per_day('complaints'):.1f} a day{refunds}"))
    w = (W - GAP * (len(cards) - 1)) / len(cards)
    return _row([_kpi(w, *c) for c in cards])


def _row(drawings):
    """Drawings side by side with a gap between them."""
    cells, widths = [], []
    for i, d in enumerate(drawings):
        if i:
            cells.append("")
            widths.append(GAP)
        cells.append(d)
        widths.append(d.width)
    t = Table([cells], colWidths=widths)
    t.setStyle(TableStyle([(k, (0, 0), (-1, -1), 0) for k in ("LEFTPADDING", "RIGHTPADDING", "TOPPADDING", "BOTTOMPADDING")] + [("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def _donut(w, h, stars):
    d = _card(w, h, "Star ratings")
    total = sum(stars.values())
    cx, cy, r = 52, (h - 20) / 2, 34
    angle = 90.0
    for n, count in stars.items():
        if not count:
            continue
        sweep = 360.0 * count / total
        if sweep >= 359.9:
            d.add(Wedge(cx, cy, r, 0, 360, fillColor=STAR_COLOR[n], strokeColor=None))
        else:
            d.add(Wedge(cx, cy, r, angle - sweep, angle, fillColor=STAR_COLOR[n], strokeColor=colors.white, strokeWidth=1))
        angle -= sweep
    if not total:
        d.add(Wedge(cx, cy, r, 0, 360, fillColor=LINE, strokeColor=None))
    d.add(Wedge(cx, cy, 21, 0, 360, fillColor=CARD, strokeColor=None))
    _text(d, cx, cy - 1, str(total), 13, FB, NAVY, "middle")
    _text(d, cx, cy - 9, "rated", 6, F, GREY, "middle")
    for i, (n, count) in enumerate(stars.items()):
        y = cy + 26 - i * 12.5
        d.add(Rect(100, y, 8, 8, rx=2, ry=2, fillColor=STAR_COLOR[n], strokeColor=None))
        _text(d, 113, y + 1, f"{n} ★", 8, FS)
        _text(d, w - 12, y + 1, f"{count}  ({round(100 * count / total) if total else 0}%)", 8, F, GREY, "end")
    return d


def _trend_chart(w, h, data):
    days = data["trend"][1:]
    d = _card(w, h, "Last 7 days")
    both = data["has_complaints"]
    d.add(Rect(w - 122 if both else w - 62, h - 15, 7, 7, fillColor=BLUE, strokeColor=None))
    _text(d, w - 112 if both else w - 52, h - 14.5, "Reviews", 7, F, GREY)
    if both:
        d.add(Rect(w - 68, h - 15, 7, 7, fillColor=RED, strokeColor=None))
        _text(d, w - 58, h - 14.5, "Complaints", 7, F, GREY)
    top = max([max(x["reviews"], x["complaints"]) for x in days] + [1])
    slot, base, room = (w - 20) / len(days), 30, h - 66
    for i, x in enumerate(days):
        left = 10 + i * slot
        bars = [(x["reviews"], BLUE)] + ([(x["complaints"], RED)] if both else [])
        bw = min(12, (slot - 6) / len(bars))
        start = left + (slot - bw * len(bars)) / 2
        for j, (v, color) in enumerate(bars):
            bh = room * v / top
            d.add(Rect(start + j * bw, base, bw - 1, max(bh, 0.8), fillColor=color, strokeColor=None))
            if v:
                _text(d, start + j * bw + (bw - 1) / 2, base + bh + 2, str(v), 6.5, FS, color, "middle")
        mid = left + slot / 2
        last = i == len(days) - 1
        _text(d, mid, 19, f"{x['day']:%a} {x['day'].day}", 6.5, FB if last else F, NAVY if last else GREY, "middle")
        _text(d, mid, 9, f"{x['avg']:.1f}★" if x["avg"] is not None else "–", 6.5, F, GREY, "middle")
    return d


def _bars(w, h, title, items, color, empty):
    """items = [(label, count, note)]"""
    d = _card(w, h, title)
    if not items:
        _text(d, 10, h - 36, empty, 8, F, GREEN if "complaint" in empty else GREY)
        return d
    top = max(n for _, n, _ in items)
    for i, (label, n, note) in enumerate(items[:6]):
        y = h - 34 - i * 15
        _text(d, 10, y, label[:24], 7.5)
        room = w - 118 - 56
        d.add(Rect(112, y - 1, room, 8, rx=4, ry=4, fillColor=LINE, strokeColor=None))
        d.add(Rect(112, y - 1, max(8, room * n / top), 8, rx=4, ry=4, fillColor=color, strokeColor=None))
        _text(d, 118 + room, y, str(n), 8, FB)
        if note:
            _text(d, w - 8, y, note, 6.5, F, RED, "end")
    return d


LOW_DATA = 6    # up to this many mentions in a list: short chips (a 1 looks like a 1); more: bars scaled so a single one is never full width
SHOWN = 5       # bars per list; the rest are counted


def _list(ops, x, top, w, label, color, tint, items, reviews):
    """Queue the drawing of one list (label, then chips or bars) at offset `top` from the top of the card; return its height."""
    ops.append(("text", x, top + 9, label, 8.5, FB, color, "start"))
    start = top_y = top + 15
    if not items:
        ops.append(("text", x, start + 8, "Nothing stood out.", 7.5, F, GREY, "start"))
        return 28
    if sum(n for _, n, _ in items) <= LOW_DATA:
        cx, row = x, 0
        for name, n, _ in items:
            text = f"{name} ×{n}"
            wd = stringWidth(text, F, 7.5) + 14
            if cx + wd > x + w and cx > x:
                cx, row = x, row + 1
            ops.append(("rect", cx, start + row * 18, wd, 14, tint))
            ops.append(("text", cx + 7, start + row * 18 + 10, text, 7.5, FS, color, "start"))
            cx += wd + 5
        return 15 + (row + 1) * 18
    scale = max(max(n for _, n, _ in items), SHOWN)
    room = w * 0.55 - 50
    y = start
    for name, n, top in items[:SHOWN]:
        ops.append(("text", x, y + 8, name[:22], 7.5, F, NAVY, "start"))
        ops.append(("rect", x + w * 0.45, y + 1, room, 7, LINE))
        ops.append(("rect", x + w * 0.45, y + 1, max(6, room * n / scale), 7, color))
        share = f" · {round(100 * n / reviews)}%" if reviews else ""
        ops.append(("text", x + w, y + 8, f"{n}{share}", 7.5, FB, NAVY, "end"))
        if top:
            ops.append(("text", x, y + 16, f"mostly {top['outlet'][:26]} ({top['count']})", 6.5, F, GREY, "start"))
        y += 20 if top else 13.5
    more = len(items) - SHOWN
    if more > 0:
        ops.append(("text", x, y + 6, f"+ {more} more", 7, F, GREY, "start"))
        y += 10
    return y - top_y + 6


def _voice(data):
    """One panel for the week: what reviews praised and complained about, and the complaints raised. Short chips when there is little to
    say, scaled bars when there is a lot, and a note when the week has few reviews."""
    week, ops = data["week"], []
    cw, reviews = (W - 20 - 20) / 2, week["reviews"]
    tup = lambda xs: [(x["name"], x["count"], x.get("top")) for x in xs]
    left = _list(ops, 10, 28, cw, "Praised", GREEN, GREEN_BG, tup(week["praised"]), reviews)
    right = _list(ops, 10 + cw + 20, 28, cw, "Complained about, and where", RED, RED_BG, tup(week["criticised"]), reviews)
    height = 28 + max(left, right)
    if data["has_complaints"]:
        types = tup(week["complaint_types"])
        if types:
            height += 4 + _list(ops, 10, height + 4, W - 20, f"Complaints raised ({week['complaints']})", RED, RED_BG, types, week["complaints"])
        else:
            ops.append(("text", 10, height + 16, "No complaints raised in the last 7 days.", 7.5, F, GREEN, "start"))
            height += 24
    height += 4
    d = _card(W, height)
    _text(d, 10, height - 14, "What customers said, last 7 days", 9, FB)
    _text(d, W - 10, height - 14, f"{reviews} review{'s' if reviews != 1 else ''}", 7.5, F, GREY, "end")
    for op in ops:
        if op[0] == "text":
            _, x, off, s, size, font, color, anchor = op
            _text(d, x, height - off, s, size, font, color, anchor)
        else:
            _, x, off, w, h, fill = op
            d.add(Rect(x, height - off - h, w, h, rx=min(7.5, h / 2), ry=min(7.5, h / 2), fillColor=fill, strokeColor=None))
    return d


def _quote(q, color):
    """The customer's words with who, where and when in small grey type after them: one paragraph, not two."""
    meta = f'<font size="6.8" color="#6B7585">  <font color="{color}" name="{FB}">{q["stars"]} ★</font> · {escape(q["outlet"])} · {escape(q["app"])} · {q["day"]}</font>'
    return [Paragraph(f'“{escape(q["text"])}”{meta}', BODY), Spacer(1, 2.5)]


def _safety_cards(data):
    """A review that says the food made someone ill or was unsafe: always on top, in the customer's own words, with how many and where."""
    week = data.get("week") or {}
    qs = week.get("quotes", {}).get("safety") or []
    if not qs:
        return []
    n, outlets = week["safety_count"], week["safety_outlets"]
    where = ", ".join(outlets[:3]) + (f" and {len(outlets) - 3} more" if len(outlets) > 3 else "")
    head = f'{n} review{"s" if n != 1 else ""} in the last 7 days {"says" if n == 1 else "say"} the food made someone ill or was unsafe · {escape(where)}'
    cells = [Paragraph(f'<font color="#C4302B" name="{FB}">Food safety: {head}</font>', _style("fs", 8.5, FB, RED)), Spacer(1, 3)]
    for q in qs:
        cells += _quote(q, "#C4302B")
    tail = (f"+ {n - len(qs)} more on the Reviews page. " if n > len(qs) else "") + "Check the batch and the outlet today, and reply to the customer."
    cells.append(Paragraph(tail, SMALL))
    t = Table([[cells]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), RED_BG), ("LINEBEFORE", (0, 0), (0, -1), 4, RED), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return [t, Spacer(1, GAP)]


def _voice_quotes(data):
    """A quiet week: what customers actually wrote, praised on the left, complained about on the right."""
    week = data["week"]
    qs = week["quotes"]

    def side(title, color, items, more, empty):
        cells = [Paragraph(f'<font name="{FB}" color="{color}">{title}</font>', _style("vt", 8.5, FB, color)), Spacer(1, 2)]
        for q in items:
            cells += _quote(q, color)
        if more:
            cells.append(Paragraph(f"+ {more} more on the Reviews page", SMALL))
        if not items:
            cells.append(Paragraph(empty, SMALL))
        return cells

    inner = Table([[side("Praised", "#12803F", qs["praised"], qs["praised_more"], "No written praise this week."),
                    side("Complained about", "#C4302B", qs["complained"], qs["complained_more"], "No written complaints this week.")]],
                  colWidths=[(W - 20) / 2] * 2)
    inner.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (0, 0), 12),
                               ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    rows = [[Paragraph(f'<font name="{FB}">What customers said, last 7 days</font>  <font size="7" color="#6B7585">{week["reviews"]} review{"s" if week["reviews"] != 1 else ""}</font>', _style("vh", 9, FB))],
            [inner]]
    if data["has_complaints"]:
        types = " · ".join(f"{escape(x['name'])} ×{x['count']}" for x in week["complaint_types"])
        rows.append([Paragraph(f'<font name="{FB}" color="#C4302B">Complaints raised ({week["complaints"]})</font>  ' + (types or "none"), BODY)])
    t = Table(rows, colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CARD), ("BOX", (0, 0), (-1, -1), 0.6, LINE), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                           ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (0, 0), 6), ("BOTTOMPADDING", (0, -1), (-1, -1), 6)]))
    return t


def _table(rows, widths, extra=()):
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                           *extra]))
    return t


def _scorecard(data):
    """Red: two or more 1–2★ reviews or complaints. Amber: one, or an average under 4. Green: the rest. A big client's good outlets are
    summed up in one row, and each outlet's reviews are split by app in small print under its name."""
    both = data["has_complaints"]
    head = ["Outlet", "Reviews", "Rating", "1–2★"] + (["Complaints"] if both else []) + ["Status"]
    rows, extra = [[Paragraph(h, HEAD) for h in head]], []
    colors = {"Act today": RED_BG, "Watch": AMBER_BG, "Good": GREEN_BG}
    for i, o in enumerate(data["scorecard"], 1):
        small = f'<br/><font color="#6B7585" size="7">{escape(o["apps"])}</font>' if o.get("apps") else ""
        rows.append([Paragraph(escape(o["name"]) + small, BODY), str(o["reviews"]), f"{o['avg']:.1f} ★" if o["avg"] is not None else "–", str(o["low"])]
                    + ([str(o["complaints"])] if both else []) + [o["status"]])
        extra.append(("BACKGROUND", (-1, i), (-1, i), colors[o["status"]]))
    g = data.get("scorecard_good")
    if g:
        rows.append([Paragraph(f'{g["outlets"]} more outlets, all good', BODY), str(g["reviews"]), f"{g['avg']:.1f} ★" if g["avg"] is not None else "–", "0"]
                    + (["0"] if both else []) + ["Good"])
        extra.append(("BACKGROUND", (-1, len(rows) - 1), (-1, len(rows) - 1), GREEN_BG))
    n = len(head)
    widths = [W * 0.34] + [W * 0.66 / (n - 1)] * (n - 1)
    table = _table(rows, widths, [("FONTNAME", (1, 1), (-1, -1), F), ("FONTSIZE", (1, 1), (-1, -1), 8.5), ("FONTNAME", (-1, 1), (-1, -1), FS),
                                  ("ALIGN", (1, 0), (-1, -1), "CENTER"), *extra])
    if data.get("scorecard_more"):
        return [table, Paragraph(f"…and {data['scorecard_more']} more outlets that need a look are on the Reviews page.", SMALL)]
    return [table]


def _by_app(data):
    """One row per app: reviews, rating, 1–2★ reviews and complaints."""
    both = data["has_complaints"]
    head = ["App", "Reviews", "Rating", "1–2★"] + (["Complaints"] if both else [])
    rows = [[Paragraph(h, HEAD) for h in head]]
    for a in data["apps"]:
        rows.append([Paragraph(escape(a["name"]), BODY), str(a["count"]), f"{a['avg']:.1f} ★" if a["avg"] is not None else "–", str(a["low"])]
                    + ([str(a["complaints"])] if both else []))
    widths = [W * 0.34] + [W * 0.66 / (len(head) - 1)] * (len(head) - 1)
    return _table(rows, widths, [("FONTNAME", (1, 1), (-1, -1), F), ("FONTSIZE", (1, 1), (-1, -1), 8.5), ("ALIGN", (1, 0), (-1, -1), "CENTER")])


def _review_cards(data):
    out = []
    for a in data["action"]:
        state = f'<font color="#12803F">replied</font>' if a["replied"] else f'<font color="#C4302B" name="{FB}">not replied yet</font>'
        t = Table([[[Paragraph(f'<font color="#C4302B" name="{FB}">{a["stars"]} ★</font>  {escape(a["outlet"])} · {escape(a["app"])} · {escape(a["author"])} · {state}', SMALL),
                     Paragraph(escape(a["text"]) or "<i>Rating only, no text</i>", BODY)]]], colWidths=[W])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CARD), ("LINEBEFORE", (0, 0), (0, -1), 3, RED), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        out += [t, Spacer(1, 3)]
    if data["action_more"]:
        out.append(Paragraph(f"…and {data['action_more']} more on the Reviews page.", SMALL))
    return out or [Paragraph("No 1–2★ reviews. Well done.", _style("ok", 9, FS, GREEN))]


def _case_table(cases, dated=False):
    """dated: show when each was raised (the open ones come from several days)."""
    if not cases:
        return Paragraph("No complaints. Well done.", _style("ok2", 9, FS, GREEN))
    rows = [[Paragraph(h, HEAD) for h in ("Outlet", "Problem", "What the customer said", f"Amount ({RUPEE.strip()})", "State")]]
    for c in cases:
        state = escape(c["state"] or ("Open" if c["open"] else "Closed"))
        if c["open"] and c["expires"]:
            state += (f'<br/><font color="#6B7585">time to answer passed {c["expires"]:%d %b}</font>' if c["late"]
                      else f'<br/><font color="#C4302B">answer by {c["expires"]:%d %b %H:%M}</font>')
        if dated:
            state = f'raised {c["raised"]:%d %b}<br/>{state}'
        said = escape(c["text"] or "–") + (f'<br/><font color="#6B7585">{escape(c["items"])}</font>' if c["items"] else "")
        rows.append([Paragraph(f'{escape(c["outlet"])}<br/><font color="#6B7585">{escape(c["app"])} #{escape(c["order"])}</font>', BODY),
                     Paragraph(escape(c["type"]), BODY), Paragraph(said, BODY), indian(round(c["amount"])) if c["amount"] else "–", Paragraph(state, BODY)])
    t = _table(rows, [W * 0.21, W * 0.13, W * 0.38, W * 0.11, W * 0.17], [("FONTNAME", (3, 1), (3, -1), F), ("FONTSIZE", (3, 1), (3, -1), 8.5), ("VALIGN", (0, 1), (-1, -1), "TOP")])
    return t


def _open_section(data):
    n, late, above = data["open_count"], data["open_late"], data["open_above"]
    out = [Paragraph(f"Still open, last 7 days ({n})", H)]
    if not n:
        return out + [Paragraph("Nothing is waiting. Well done.", _style("ok3", 9, FS, GREEN))]
    notes = ([f"{above} of them are in the table above"] if above else []) + ([f"time to answer has passed for {late}"] if late else [])
    if notes:
        out += [Paragraph(escape("; ".join(notes).capitalize() + "."), SMALL), Spacer(1, 4)]
    if data["open_list"]:
        out.append(_case_table(data["open_list"], dated=True))
    if data["open_more"]:
        out.append(Paragraph(f"…and {data['open_more']} more on the Complaints page.", SMALL))
    return out


def _replies(data):
    r = data.get("replies")
    if not r:
        return []
    w = (W - GAP * 2) / 3
    cards = []
    for label, value, color in (("REPLIES WE SENT", r["sent"], GREEN), ("TO 1–2★ REVIEWS", r["low"], RED if r["low"] else GREY),
                                ("STILL WAITING", r["open"], AMBER if r["open"] else GREY)):
        d = _card(w, 36)
        _text(d, 9, 24, label, 7, FS, GREY)
        _text(d, 9, 7, str(value), 15, FB, color)
        cards.append(d)
    out = [Paragraph("Replies we sent for you", H), _row(cards), Spacer(1, 4)]
    if r["sent"]:
        thanks = f" {r['thanks']} were Swiggy's ready-made thank-you." if r["thanks"] else ""
        out.append(Paragraph(f"Typically replied {r['speed']} after the review.{thanks}", SMALL))
    for x in r["examples"]:
        stars = f"{x['stars']} ★ · " if x["stars"] is not None else ""
        t = Table([[[Paragraph(f"{stars}{escape(x['outlet'])} · {escape(x['app'])}", SMALL), Paragraph(escape(x["review"]) or "<i>Rating only, no text</i>", BODY),
                     Paragraph(f'<font color="#12803F" name="{FB}">Our reply:</font> {escape(x["reply"])}', BODY)]]], colWidths=[W])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CARD), ("LINEBEFORE", (0, 0), (0, -1), 3, GREEN), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        out += [Spacer(1, 4), t]
    return out


def _header(data):
    d = Drawing(W, 56)
    d.add(Rect(0, 0, W, 56, rx=10, ry=10, fillColor=NAVY, strokeColor=None))
    _text(d, 14, 32, data["brand"], 17, FB, colors.white)
    title = "Reviews and complaints" if data["has_complaints"] else "Reviews"
    _text(d, 14, 14, f"{title} · {data['day']:%A}, {data['day'].day} {data['day']:%b %Y}", 9, F, colors.HexColor("#C7D2E5"))
    _text(d, W - 14, 24, "SocialSpork", 10, FB, colors.HexColor("#8FC3EC"), "end")
    return d


def build_review_pdf(data: dict) -> bytes:
    half = (W - GAP) / 2
    story = [_header(data), Spacer(1, GAP), _kpis(data), Spacer(1, GAP)]
    if data.get("apps"):
        story += [_by_app(data), Spacer(1, GAP)]
    story += [_row([_donut(half, 108, data["stars"]), _trend_chart(half, 108, data)]), Spacer(1, GAP)]
    if data.get("week"):
        story += _safety_cards(data)
        story.append(_voice_quotes(data) if data["week"]["small"] else _row([_voice(data)]))
    else:
        topics = [(t["name"], t["count"], f"{t['low']} at 1–2★" if t["low"] else "") for t in data["topics"]]
        if data["has_complaints"]:
            types = [(t["name"], t["count"], "") for t in data["complaint_types"]]
            story.append(_row([_bars(half, 126, "What reviews talk about", topics, BLUE, "No written reviews."),
                               _bars(half, 126, "What complaints are about", types, RED, "No complaints.")]))
        else:
            story.append(_bars(W, 126, "What reviews talk about", topics, BLUE, "No written reviews."))
    story += [*_replies(data), Paragraph("Outlet scorecard", H), *_scorecard(data), Paragraph("Reviews that need a reply or a fix (1–2★)", H), *_review_cards(data)]
    if data["has_complaints"]:
        story += [Paragraph("Complaints", H), _case_table(data["cases"])]
        if data["cases_more"]:
            story.append(Paragraph(f"…and {data['cases_more']} more on the Complaints page.", SMALL))
        story += _open_section(data)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(F, 7)
        canvas.setFillColor(GREY)
        canvas.drawString(MARGIN, 7 * mm, f"{data['brand']} · from the figures SocialSpork had when this was sent")
        canvas.drawRightString(A4[0] - MARGIN, 7 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=14 * mm,
                      title=f"{data['brand']}: reviews and complaints, {data['day']:%d %b %Y}").build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
