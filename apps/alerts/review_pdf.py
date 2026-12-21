"""The daily report as one narrow page that reads on a phone: a verdict, three figures with a small chart, what needs action,
and the worst outlets. Takes the figures review_report.build() collects and adds nothing of its own."""

import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, PolyLine, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.metrics.report_pdf import F, FB, FS, GREEN, GREY, NAVY, RED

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


PAGE_W, PAD = 420, 26
INNER = PAGE_W - 2 * PAD
INK, SOFT = colors.HexColor("#111827"), colors.HexColor("#6B7280")
RULE, PANEL = colors.HexColor("#ECEEF2"), colors.HexColor("#F6F7F9")
BAD, GOOD, GOOD_BG = colors.HexColor("#D92D20"), colors.HexColor("#067647"), colors.HexColor("#ECFDF3")
SHADES = [colors.HexColor(c) for c in ("#F2F4F7", "#FECDCA", "#F97066", "#B42318")]


def _p(text, size=10, font=F, color=INK, lead=None, **kw):
    return Paragraph(text, _style("p", size, font, color, lead or size * 1.35, **kw))


def _box(rows, widths, *style):
    t = Table(rows, colWidths=widths)
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP"), *style]))
    return t


def _panel(text, fill, color=INK, width=INNER):
    return _box([[_p(text, 9.5, color=color)]], [width], ("BACKGROUND", (0, 0), (-1, -1), fill), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8))


def _reply(reply, width):
    return _panel(f'<font name="{FB}" color="#067647">{reply["by"]}:</font> {escape(reply["text"])}', PANEL, width=width)


def _spark(values, width):
    d = Drawing(width, 26)
    low, span = min(values), (max(values) - min(values)) or 1
    points = [(3 + i * (width - 20) / max(len(values) - 1, 1), 4 + (v - low) * 18 / span) for i, v in enumerate(values)]
    d.add(PolyLine([c for p in points for c in p], strokeColor=colors.HexColor("#9CA3AF"), strokeWidth=1.3))
    d.add(Circle(*points[-1], 2.6, fillColor=BAD, strokeColor=None))
    return d


def _figures(data):
    width = INNER / len(data["figures"])
    cells = []
    for f in data["figures"]:
        arrow = "▲ " if f["change"] > 0 else "▼ " if f["change"] < 0 else ""
        usual = _p(f"{arrow}usual {f['usual']}", 9, color=BAD if f["change"] > 0 else GOOD if f["change"] < 0 else SOFT) if f["usual"] is not None else _p("yesterday", 9, color=SOFT)
        cells.append([_p(f["label"], 9, color=SOFT), _p(f["value"], 23, FB), usual, _spark(f["series"], width - 8)])
    return _box([cells], [width] * len(cells))


def _action(i, a):
    dot = Drawing(18, 18)
    dot.add(Circle(9, 9, 9, fillColor=INK, strokeColor=None))
    dot.add(String(9, 5.6, str(i), fontName=FB, fontSize=9.5, fillColor=colors.white, textAnchor="middle"))
    body = [_p(escape(a["outlet"].upper()), 8, FB, SOFT), _p(escape(a["title"]), 13.5, FB), *([_p(f"<font name=\"{FB}\">{escape(a['dish'])}</font>", 10)] if a["dish"] else []), _p(escape(a["fact"]), 9.5, FS, BAD)]
    if a["quote"]:
        body += [Spacer(1, 4), _p(f"“{escape(a['quote'])}”", 9.5, color=SOFT)]
    if a["quote_dish"]:
        body.append(_p(f"Dish: {escape(a['quote_dish'])}", 8.5, FS))
    if a["order"]:
        body += [Spacer(1, 2), _p(escape(a["order"]), 8.5, color=SOFT)]
    if a["reply"]:
        body += [Spacer(1, 6), _reply(a["reply"], INNER - 28)]
    return _box([[dot, body]], [28, INNER - 28], ("LINEABOVE", (0, 0), (-1, 0), 0.8, RULE), ("TOPPADDING", (0, 0), (-1, -1), 11), ("BOTTOMPADDING", (0, 0), (-1, -1), 11))


def _written(data):
    rows = [[[_p(f'<font name="{FS}" color="#D92D20">{w["stars"]} ★</font> <font color="#6B7280">{escape(w["outlet"])} · {escape(w["app"])}</font>', 8.5),
              _p(f"“{escape(w['text'])}”", 9.5),
              *([_p(f"Dish: {escape(w['dishes'])}", 8.5, FS)] if w["dishes"] else []),
              *([_p(escape(w["order"]), 8.5, color=SOFT)] if w["order"] else []),
              *([Spacer(1, 4), _reply(w["reply"], INNER)] if w["reply"] else [])]] for w in data["wrote"]]
    return _box(rows, [INNER], ("LINEABOVE", (0, 0), (-1, -1), 0.8, RULE), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7))


def _dishes(data):
    both = data["has_complaints"]
    widths = [46] + ([60] if both else [])
    rows = [[_p("", 8), _p("Reviews", 8, color=SOFT, alignment=2)] + ([_p("Complaints", 8, color=SOFT, alignment=2)] if both else [])]
    for x in data["dishes"]:
        rows.append([[_p(escape(x["name"]), 10, FB), _p(escape(x["note"]), 8.5, color=SOFT)], _p(str(x["reviews"]), 12, FB, alignment=2)]
                    + ([_p(str(x["complaints"]), 12, FB, BAD, alignment=2)] if both else []))
    return _box(rows, [INNER - sum(widths), *widths], ("LINEABOVE", (0, 0), (-1, -1), 0.8, RULE), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7))


def _outlets(data):
    both = data["has_complaints"]
    head = [_p("", 8), _p("", 8), _p("Reviews", 8, color=SOFT, alignment=2)] + ([_p("Complaints", 8, color=SOFT, alignment=2)] if both else []) + [_p("", 8)]
    rows = [head]
    for o in data["outlets"]:
        squares, top = Drawing(100, 11), max(max(x["days"]) for x in data["outlets"]) or 1
        for i, n in enumerate(o["days"]):
            squares.add(Rect(i * 13, 0, 11, 11, rx=2, ry=2, fillColor=SHADES[0 if not n else min(3, 1 + int(2.999 * (n - 1) / top))], strokeColor=None))
        c = o["change"]
        change = "" if c is None or not c else f"{'▲' if c > 0 else '▼'} {abs(c)}"
        rows.append([_p(escape(o["name"]), 9.5, FS), squares, _p(str(o["reviews"]), 10, FB, alignment=2)] + ([_p(str(o["complaints"]), 10, FB, alignment=2)] if both else []) + [_p(change, 9, color=BAD if (c or 0) > 0 else GOOD, alignment=2)])
    widths = [96, 42] + ([54] if both else []) + [34]
    return _box(rows, [INNER - sum(widths), *widths], ("LINEABOVE", (0, 0), (-1, -1), 0.8, RULE), ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"))


def build_review_pdf(data: dict) -> bytes:
    day = data["day"]
    story = [_p(f'<font name="{FB}">SocialSpork</font> <font color="#6B7280">· {escape(data["brand"])} · {day:%a} {day.day} {day:%b}</font>', 9.5),
             Spacer(1, 14), _p(escape(data["headline"]), 19, FB, lead=23), Spacer(1, 4)]
    if data["summary"]:
        story.append(_p(escape(data["summary"]), 10, color=SOFT))
    if data["unsafe"]:
        times = "once" if data["unsafe"] == 1 else f"{data['unsafe']} times"
        story += [Spacer(1, 10), _panel(f'<font name="{FB}">Unsafe food reported {times} in 7 days.</font> Latest: {escape(data["unsafe_at"])}', RED_BG, BAD)]
    story += [Spacer(1, 16), _figures(data), Spacer(1, 18)]
    if data["dishes"]:
        story += [_p(f'<font name="{FB}">Food complained about</font> <font size="8.5" color="#6B7280">last 7 days</font>', 12), Spacer(1, 7), _dishes(data), Spacer(1, 16)]
    if data["actions"]:
        story += [_p("Needs action today", 12, FB), Spacer(1, 7), *[_action(i, a) for i, a in enumerate(data["actions"], 1)]]
    if data["better"]:
        story += [Spacer(1, 4), _panel(f'<font name="{FB}">Getting better:</font> {escape(data["better"])}', GOOD_BG, GOOD)]
    if data["wrote"]:
        story += [Spacer(1, 16), _p("What customers wrote yesterday", 12, FB), Spacer(1, 7), _written(data)]
    if data["outlets"]:
        story += [Spacer(1, 18), _p(f'<font name="{FB}">Outlets</font> <font size="8.5" color="#6B7280">last 7 days, darker = more problems</font>', 12), Spacer(1, 7), _outlets(data)]

    height = sum(f.wrap(INNER, 10000)[1] for f in story) + 2 * PAD + 14
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=(PAGE_W, height), leftMargin=PAD - 6, rightMargin=PAD - 6, topMargin=PAD - 6, bottomMargin=PAD - 6,
                      title=f"{data['brand']}: {day:%d %b %Y}").build(story)
    return out.getvalue()
