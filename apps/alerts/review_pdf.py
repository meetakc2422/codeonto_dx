"""The daily report as one narrow page that reads on a phone: two big numbers, the three dishes and the three outlets with the
most trouble, and unsafe food when reported. Takes the figures review_report.build() collects and adds nothing of its own."""

import io

from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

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


PAGE_W, PAD = 360, 18  # a phone-shaped page; its height fits what there is to say


def _fit(text, width, size, font=F):
    """The text, cut with … when it is wider than `width`."""
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _number(d, x, y, w, value, label):
    d.add(Rect(x, y, w, 96, rx=12, ry=12, fillColor=RED_BG if value else GREEN_BG, strokeColor=None))
    _text(d, x + w / 2, y + 36, str(value), 46, FB, RED if value else GREEN, "middle")
    _text(d, x + w / 2, y + 14, label, 11, FS, NAVY, "middle")


def build_review_pdf(data: dict) -> bytes:
    inner = PAGE_W - 2 * PAD
    sections = [(title, rows) for title, rows in (("Fix this food", data["dishes"]), ("Check these outlets", data["outlets"])) if rows]
    money = data["has_complaints"] and data["refunds"]
    height = 72 + 110 + (22 if money else 0) + (46 if data["unsafe"] else 0) + sum(46 + 42 * len(rows) for _, rows in sections) + 20
    d = Drawing(PAGE_W, height)
    d.add(Rect(0, height - 60, PAGE_W, 60, fillColor=NAVY, strokeColor=None))
    _text(d, PAD, height - 30, _fit(data["brand"], inner, 20, FB), 20, FB, colors.white)
    _text(d, PAD, height - 48, f"{data['day']:%A} {data['day'].day} {data['day']:%b}", 11, F, colors.HexColor("#C7D2E5"))
    y = height - 72 - 96
    if data["has_complaints"]:
        w = (inner - 10) / 2
        _number(d, PAD, y, w, data["low"], "bad reviews")
        _number(d, PAD + w + 10, y, w, data["complaints"], "complaints")
    else:
        _number(d, PAD, y, inner, data["low"], "bad reviews")
    if money:
        y -= 22
        _text(d, PAGE_W / 2, y + 5, f"{RUPEE}{indian(data['refunds'])} refunded", 11, FS, GREY, "middle")
    if data["unsafe"]:
        y -= 46
        d.add(Rect(PAD, y, inner, 36, rx=8, ry=8, fillColor=RED, strokeColor=None))
        times = "once" if data["unsafe"] == 1 else f"{data['unsafe']} times"
        _text(d, PAD + 10, y + 21, f"Unsafe food reported {times} in 7 days", 11.5, FB, colors.white)
        _text(d, PAD + 10, y + 8, _fit(f"Latest: {data['unsafe_at']}", inner - 20, 9.5), 9.5, F, colors.white)
    for title, rows in sections:
        y -= 46
        _text(d, PAD, y + 14, title, 15, FB)
        _text(d, PAGE_W - PAD, y + 14, "last 7 days", 9, F, GREY, "end")
        for row in rows:
            y -= 42
            d.add(Rect(PAD, y + 4, inner, 36, rx=8, ry=8, fillColor=CARD, strokeColor=None))
            d.add(Rect(PAD, y + 4, 4, 36, fillColor=RED, strokeColor=None))
            _text(d, PAD + 14, y + (25 if row["problem"] else 18), _fit(row["name"], inner - 70, 12, FS), 12, FS)
            if row["problem"]:
                _text(d, PAD + 14, y + 11, row["problem"], 9.5, F, GREY)
            _text(d, PAGE_W - PAD - 12, y + 15, str(row["count"]), 20, FB, RED, "end")

    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(PAGE_W, height))
    page.setTitle(f"{data['brand']}: {data['day']:%d %b %Y}")
    renderPDF.draw(d, page, 0, 0)
    page.showPage()
    page.save()
    return out.getvalue()
