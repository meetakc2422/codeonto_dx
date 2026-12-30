"""The look of the payout PDFs (statement and analytics): a strip in the platform's colour, a header card, and a table with a row per
statement line, money taken in red and money earned in blue or green, each amount with its share of sales. share.py makes the pages."""

import io
import re
from dataclasses import dataclass
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from apps.metrics import report_pdf as look

STRIP, EDGE = 30, 16  # the coloured strip on the left, and the white margin
BRAND = {"zomato": ("Zomato", HexColor("#E23744"), HexColor("#B71C2B")), "swiggy": ("Swiggy", HexColor("#F97316"), HexColor("#EA580C"))}  # name, light and deep
INK, SOFT, GRID = HexColor("#0F172A"), HexColor("#64748B"), HexColor("#DFE6EF")
# a row's tone: the background of its name and of its figures, the colour of its name and of its amounts
TONES = {"main": ("#F8FAFC", "#F1F5F9", "#0F172A", "#2563EB"), "in": ("#EFF6FF", "#EFF6FF", "#1D4ED8", "#2563EB"), "out": ("#FEF2F2", "#FEF2F2", "#B91C1C", "#DC2626"),
         "back": ("#F0FDF4", "#F0FDF4", "#15803D", "#16A34A"), "plain": ("#FFFFFF", "#FFFFFF", "#475569", "#334155"), "net": ("#DBEAFE", "#DBEAFE", "#0F172A", "#1D4ED8")}
MAIN = re.compile(r"gross sales|order value|customer paid|earnings|estimated", re.I)  # sales lines and the statement's own subtotals


@dataclass
class Sheet:
    """One page: columns are (small line, big line, small line under it), rows are (orders|section|item|net, name, [(amount, share), ...])."""

    platform: str
    title: str
    name: str      # the brand, or the brand and outlet
    period: str
    columns: list
    rows: list
    note: str = ""


def tones(rows: list) -> list[str]:
    out, parent = [], "plain"
    for kind, label, cells in rows:
        amounts = [a for a, _ in cells if a not in ("-", "") and not re.fullmatch(r"\D*0", a)]
        minus = sum(a.startswith("-") for a in amounts)
        if kind in ("orders", "net"):
            tone = "plain" if kind == "orders" else "net"
        elif kind == "section" and MAIN.search(label):
            tone = "main"
        elif not amounts:
            tone = "plain"
        else:
            tone = "out" if minus * 2 >= len(amounts) else "in" if kind == "item" and parent == "main" else "back"
        if kind == "section":
            parent = tone
        out.append(tone)
    return out


def _table(s: Sheet, width: float, line: float) -> Table:
    n = len(s.columns)
    size = max(5.8, min({1: 10, 2: 9.5, 3: 8.5, 4: 7.4, 5: 7.6}.get(n, 7), line * 0.5))
    pad = max(0.8, (line - size * 1.25) / 2)
    st = lambda font, color, align=0, indent=0, f=size: ParagraphStyle("c", fontName=font, fontSize=f, leading=f * 1.25, textColor=HexColor(color), alignment=align, leftIndent=indent)
    head = st(look.FB, "#FFFFFF", 1)
    body = [[Paragraph("METRICS", st(look.FB, "#FFFFFF"))] + [Paragraph("<br/>".join(x for x in (
        f'<font size="{size * 0.8:.1f}">{escape(small)}</font>' if small else "", escape(big), f'<font name="{look.F}" size="{size * 0.72:.1f}">{escape(under)}</font>' if under else "") if x), head)
        for small, big, under in s.columns]]
    label = width * {1: 0.42, 2: 0.36, 3: 0.31, 4: 0.27}.get(n, 0.24)
    style = [("BACKGROUND", (0, 0), (0, 0), BRAND[s.platform][1]), ("BACKGROUND", (1, 0), (-1, 0), BRAND[s.platform][2])]
    for i, ((kind, name, cells), tone) in enumerate(zip(s.rows, tones(s.rows)), 1):
        left, right, name_color, amount_color = TONES[tone]
        strong = kind in ("section", "net")
        cell = st(look.FB if strong else look.F, amount_color, 1)
        share = lambda p: f' <font name="{look.FS}" size="{size * 0.85:.1f}" color="#6366F1" backColor="#E8EAFE">&nbsp;{p}&nbsp;</font>' if p else ""
        body.append([Paragraph(escape(name), st(look.FS if kind == "item" else look.FB, "#0F172A" if kind == "orders" else name_color, 0, size if kind == "item" else 0))]
                    + [Paragraph(escape(a) + share(p), cell) for a, p in cells])
        style += [("BACKGROUND", (0, i), (0, i), HexColor(left)), ("BACKGROUND", (1, i), (-1, i), HexColor(right))]
    return Table(body, colWidths=[label] + [(width - label) / n] * n, repeatRows=1, style=TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("INNERGRID", (0, 0), (-1, -1), 1.4, GRID), ("BOX", (0, 0), (-1, -1), 1.4, GRID), ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 1), (-1, -1), pad), ("BOTTOMPADDING", (0, 1), (-1, -1), pad),
        ("TOPPADDING", (0, 0), (-1, 0), 5), ("BOTTOMPADDING", (0, 0), (-1, 0), 6), *style]))


def _frame(c: Canvas, s: Sheet, w: float, h: float, page: int, pages: int, made: str) -> float:
    """The strip, the header card and the footer. Returns where the table starts."""
    name, light, deep = BRAND[s.platform]
    left, right = EDGE + STRIP + 12, w - EDGE
    c.saveState()
    clip = c.beginPath()
    clip.rect(EDGE, EDGE, STRIP, h - 2 * EDGE)
    c.clipPath(clip, stroke=0)
    c.linearGradient(0, h, 0, 0, (light, deep))
    c.restoreState()
    c.saveState()
    c.translate(EDGE + STRIP / 2 - 3.5, h / 2)
    c.rotate(-90)
    c.setFillColor(white)
    c.setFont(look.FB, 10)
    c.drawCentredString(0, -6 + 2.5, "S O C I A L S P O R K")
    c.restoreState()

    top, card = h - EDGE, 104
    c.setFillColor(HexColor("#EEF2F7"))
    c.setStrokeColor(HexColor("#CBD5E1"))
    c.setLineWidth(0.8)
    c.roundRect(left, top - card, right - left, card, 7, fill=1, stroke=1)
    x = left + 11
    try:
        logo = ImageReader(str(look.ASSETS / "logo-mark.png"))
        c.drawImage(logo, x, top - 34, width=22, height=23.3, mask="auto")
        x += 30
    except OSError:  # the report is worth more than its logo
        pass
    c.setFillColor(HexColor("#408FCA"))
    c.setFont(look.FB, 13.5)
    c.drawString(x, top - 21, "SocialSpork")
    c.setFillColor(SOFT)
    c.setFont(look.F, 7.5)
    c.drawString(x, top - 32, "Restaurant Analytics & Insights")
    c.drawRightString(right - 11, top - 16, f"Generated: {made}")
    c.drawRightString(right - 11, top - 26, f"Page: {page} of {pages}")
    tag = stringWidth(name, look.FB, 8) + 14
    c.setFillColor(light)
    c.roundRect(right - 11 - tag, top - 42.5, tag, 12.5, 3, fill=1, stroke=0)
    c.setFillColor(white)
    c.setFont(look.FB, 8)
    c.drawCentredString(right - 11 - tag / 2, top - 39, name)
    c.setStrokeColor(HexColor("#CBD5E1"))
    c.line(left + 11, top - 48, right - 11, top - 48)
    c.setFillColor(INK)
    c.setFont(look.FB, 15)
    c.drawString(left + 11, top - 66, s.title.upper())
    c.setFillColor(white)
    c.roundRect(left + 11, top - 96, right - left - 22, 23, 3, fill=1, stroke=0)
    c.setFillColor(light)
    c.rect(left + 11, top - 96, 2.5, 23, fill=1, stroke=0)
    c.setFillColor(SOFT)
    c.setFont(look.FS, 9)
    c.drawRightString(right - 19, top - 88, f"Period: {s.period}")
    room, size, text = right - left - 60 - stringWidth(f"Period: {s.period}", look.FS, 9), 11.5, s.name
    while size > 8 and stringWidth(text, look.FB, size) > room:
        size -= 0.5
    while len(text) > 4 and stringWidth(text, look.FB, size) > room:
        text = text[:-2].rstrip() + "…"
    c.setFillColor(INK)
    c.setFont(look.FB, size)
    c.drawString(left + 21, top - 88.5, text)

    c.setFillColor(HexColor("#94A3B8"))
    c.setFont(look.F, 7)
    c.drawCentredString((left + right) / 2, EDGE + 1, f"© {timezone.localdate().year} SocialSpork  •  Confidential report")
    return top - card - 9


def build(title: str, sheets: list[Sheet], upright: bool) -> bytes:
    """Every sheet on its own page: the table is made smaller until it fits, and only goes on to a next page when it would get too small to read."""
    w, h = (look.PAGE[1], look.PAGE[0]) if upright else look.PAGE
    left, width = EDGE + STRIP + 12, w - 2 * EDGE - STRIP - 12
    foot, start = EDGE + 14, h - EDGE - 104 - 9
    small = ParagraphStyle("n", fontName=look.F, fontSize=7.5, leading=10, textColor=SOFT)
    parts = []  # (sheet, table, its note)
    for s in sheets:
        note = Paragraph(escape(s.note), small) if s.note else None
        room = start - foot - (note.wrap(width, 100)[1] + 5 if note else 0)
        line = min(23, room / (len(s.rows) + 1.5))
        table = _table(s, width, line)
        while line > 8.5 and table.wrap(width, room)[1] > room:
            line *= 0.96
            table = _table(s, width, line)
        pieces = table.split(width, room) if table.wrap(width, room)[1] > room else [table]
        while len(pieces) > 1 and pieces[-1].wrap(width, room)[1] > room:
            pieces[-1:] = pieces[-1].split(width, room)
        parts += [(s, t, note if t is pieces[-1] else None) for t in pieces]
    buf = io.BytesIO()
    c = Canvas(buf, pagesize=(w, h))
    c.setTitle(title)
    now = timezone.localtime()
    made = f"{now.day} {now:%b %Y} at {now:%H:%M}"
    for n, (s, table, note) in enumerate(parts, 1):
        y = _frame(c, s, w, h, n, len(parts), made)
        y -= table.wrapOn(c, width, y)[1]
        table.drawOn(c, left, y)
        if note:
            note.drawOn(c, left, y - 5 - note.wrapOn(c, width, 100)[1])
        c.showPage()
    c.save()
    return buf.getvalue()
