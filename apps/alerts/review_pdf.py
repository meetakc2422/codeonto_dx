"""Yesterday's low reviews and complaints as a one-page infographic (A4 portrait): big numbers, a 7-day chart, and two coloured
grids saying which dishes and which outlets had which problem. Takes the figures review_report.build() collects; draws them,
adds nothing of its own."""

import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.metrics.report_pdf import F, FB, FS, GREEN, GREY, NAVY, RED, RUPEE, indian

AMBER = colors.HexColor("#E8910C")
CARD, LINE = colors.HexColor("#F5F7FB"), colors.HexColor("#E3E8F0")
RED_BG, AMBER_BG, GREEN_BG = colors.HexColor("#FDECEC"), colors.HexColor("#FFF4E0"), colors.HexColor("#E8F7EE")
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


def _fit(text, width, size, font=F):
    """The text, cut with … when it is wider than `width`."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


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


def _tiles(data):
    """The numbers that matter today, very large."""
    before = data["trend"][-2]
    change = lambda now, was: f"▲ {now - was} vs day before" if now > was else f"▼ {was - now} vs day before" if was > now else "same as day before"
    cards = [("1–2★ REVIEWS", str(data["low"]), change(data["low"], before["low"]), f"{data['low_unreplied']} not replied" if data["low_unreplied"] else "", data["low"])]
    if data["has_complaints"]:
        cards += [("COMPLAINTS", str(data["complaints"]), change(data["complaints"], before["complaints"]), "", data["complaints"]),
                  ("REFUNDED", f"{RUPEE}{indian(data['refunds'])}", "yesterday", "", data["refunds"]),
                  ("STILL OPEN", str(data["open_count"]), "last 7 days", f"{data['open_late']} past time to answer" if data["open_late"] else "", data["open_count"])]
    w = (W - GAP * (len(cards) - 1)) / len(cards)
    out = []
    for label, value, note, alert, n in cards:
        d = _card(w, 72, fill=RED_BG if n else GREEN_BG)
        _text(d, w / 2, 59, label, 7.5, FS, GREY, "middle")
        _text(d, w / 2, 29, value, 28 if len(value) < 7 else 20, FB, RED if n else GREEN, "middle")
        _text(d, w / 2, 17, note, 7, F, GREY, "middle")
        _text(d, w / 2, 6, alert, 7, FB, RED, "middle")
        out.append(d)
    return _row(out)


def _safety(data):
    """One red strip: how many reviews say the food made someone ill or was unsafe, and the latest one's words."""
    q = data["safety"]
    if not q:
        return []
    d = _card(W, 34, fill=RED_BG)
    d.add(Rect(0, 0, 44, 34, rx=8, ry=8, fillColor=RED, strokeColor=None))
    _text(d, 22, 11, str(data["safety_count"]), 17, FB, colors.white, "middle")
    _text(d, 54, 20, "UNSAFE FOOD reported in 7 days", 9, FB, RED)
    _text(d, 54, 8, _fit(f"“{q['text']}” · {q['outlet']} · {q['day']}", W - 64, 7.5), 7.5, F, NAVY)
    return [d, Spacer(1, GAP)]


def _legend(d, x, y, both):
    for label, color in ([("Complaints", RED)] if both else []) + [("1–2★ reviews", AMBER)]:
        d.add(Rect(x, y, 7, 7, rx=2, ry=2, fillColor=color, strokeColor=None))
        _text(d, x + 10, y + 1, label, 7, F, GREY)
        x += 14 + stringWidth(label, F, 7) + 8


def _trend(w, data):
    """Seven days, low reviews and complaints stacked."""
    h, both = 112, data["has_complaints"]
    d = _card(w, h, "Last 7 days")
    _legend(d, w - (135 if both else 75), h - 16, both)
    top = max([x["low"] + x["complaints"] for x in data["trend"]] + [1])
    slot, base, room = (w - 20) / len(data["trend"]), 18, h - 56
    for i, x in enumerate(data["trend"]):
        left, y = 10 + i * slot + slot * 0.2, base
        for n, color in ((x["complaints"], RED), (x["low"], AMBER)):
            if n:
                d.add(Rect(left, y, slot * 0.6, room * n / top, fillColor=color, strokeColor=None))
                y += room * n / top
        mid, last = left + slot * 0.3, i == len(data["trend"]) - 1
        _text(d, mid, y + 3, str(x["low"] + x["complaints"]), 8, FB, NAVY, "middle")
        _text(d, mid, 7, f"{x['day']:%a} {x['day'].day}", 7, FB if last else F, NAVY if last else GREY, "middle")
    return d


def _apps(w, data):
    """Which app the week's trouble came from."""
    h, both = 112, data["has_complaints"]
    d = _card(w, h, "By app, 7 days")
    top = max([a["low"] + a["complaints"] for a in data["apps"]] + [1])
    for i, a in enumerate(data["apps"][:4]):
        y = h - 40 - i * 22
        _text(d, 10, y + 2, a["name"], 8.5, FS)
        x = 62
        for n, color in ((a["complaints"], RED), (a["low"], AMBER)):
            if n:
                bw = (w - 62 - 36) * n / top
                d.add(Rect(x, y, bw, 11, fillColor=color, strokeColor=None))
                x += bw
        _text(d, x + 5, y + 2, str(a["low"] + a["complaints"]), 9, FB)
    return d


def _heat(n, top):
    """White to red, the deeper the more."""
    k = 0.18 + 0.82 * n / top
    return colors.Color(1 - (1 - RED.red) * k, 1 - (1 - RED.green) * k, 1 - (1 - RED.blue) * k)


def _grid(title, rows, data, note):
    """One row per dish or outlet: a bar of how much, then one coloured cell per kind of problem."""
    both, problems = data["has_complaints"], data["problems"]
    name_w, bar_w, line, head = 160, 130, 18, 42
    cell = (W - 20 - name_w - bar_w) / len(problems)
    h = head + line * max(len(rows), 1) + (14 if note else 6)
    d = _card(W, h, title)
    _legend(d, 10 + name_w, h - head + 6, both)
    for j, (_, label) in enumerate(problems):
        x = 10 + name_w + bar_w + j * cell + cell / 2
        for i, word in enumerate(label.split(" / ")):
            _text(d, x, h - 16 - i * 9 - (9 if " / " not in label else 0), word + (" /" if i == 0 and " / " in label else ""), 7, FS, GREY, "middle")
    top = max([r["complaints"] + r["reviews"] for r in rows] + [1])
    hot = max([r["problems"][k] for r in rows for k, _ in problems] + [1])
    for i, r in enumerate(rows):
        y = h - head - (i + 1) * line
        _text(d, 10, y + 5, _fit(r["name"], name_w - 8, 8), 8, F, NAVY)
        x = 10 + name_w
        for n, color in ((r["complaints"], RED), (r["reviews"], AMBER)):
            if n:
                bw = (bar_w - 28) * n / top
                d.add(Rect(x, y + 3, bw, 10, fillColor=color, strokeColor=None))
                x += bw
        _text(d, x + 4, y + 5, str(r["complaints"] + r["reviews"]), 8.5, FB)
        for j, (k, _) in enumerate(problems):
            n, cx = r["problems"][k], 10 + name_w + bar_w + j * cell
            d.add(Rect(cx + 1.5, y + 1, cell - 3, line - 2.5, rx=3, ry=3, fillColor=_heat(n, hot) if n else colors.white, strokeColor=None))
            if n:
                _text(d, cx + cell / 2, y + 5, str(n), 8.5, FB, colors.white if n / hot > 0.45 else NAVY, "middle")
    if not rows:
        _text(d, 10, h - head - 12, "Nothing could be named.", 8, F, GREY)
    if note:
        _text(d, 10, 5, note, 6.8, F, GREY)
    return d


def _header(data):
    d = Drawing(W, 46)
    d.add(Rect(0, 0, W, 46, rx=10, ry=10, fillColor=NAVY, strokeColor=None))
    _text(d, 14, 24, data["brand"], 17, FB, colors.white)
    _text(d, 14, 9, f"What went wrong · {data['day']:%A}, {data['day'].day} {data['day']:%b %Y}", 9, F, colors.HexColor("#C7D2E5"))
    _text(d, W - 14, 19, "SocialSpork", 10, FB, colors.HexColor("#8FC3EC"), "end")
    return d


def build_review_pdf(data: dict) -> bytes:
    left = (W - GAP) * 0.66
    unnamed = data["unnamed_reviews"] + data["unnamed_complaints"]
    dish_note = " · ".join(x for x in (f"+ {data['dishes_more']} more dishes" if data["dishes_more"] else "", f"{unnamed} did not say which dish" if unnamed else "") if x)
    story = [_header(data), Spacer(1, GAP), _tiles(data), Spacer(1, GAP), *_safety(data),
             _row([_trend(left, data), _apps(W - GAP - left, data)]), Spacer(1, GAP),
             _grid("Which food, what problem · 7 days", data["dishes"], data, dish_note), Spacer(1, GAP),
             _grid("Which outlet, what problem · 7 days", data["outlets"], data, f"+ {data['outlets_more']} more outlets" if data["outlets_more"] else "")]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(F, 7)
        canvas.setFillColor(GREY)
        canvas.drawString(MARGIN, 7 * mm, f"{data['brand']} · from the figures SocialSpork had when this was sent")
        canvas.drawRightString(A4[0] - MARGIN, 7 * mm, "Full reviews and complaints are in your dashboard")
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=MARGIN, bottomMargin=12 * mm,
                      title=f"{data['brand']}: low reviews and complaints, {data['day']:%d %b %Y}").build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
