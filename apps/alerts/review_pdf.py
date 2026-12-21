"""Yesterday's low reviews and complaints, and the dishes they name, as a PDF (A4 portrait), attached to the daily review email. Takes the
figures review_report.build() collects; draws them, adds nothing of its own."""

import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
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


def _quote(q, color):
    """The customer's words with who, where and when in small grey type after them: one paragraph, not two."""
    meta = f'<font size="6.8" color="#6B7585">  <font color="{color}" name="{FB}">{q["stars"]} ★</font> · {escape(q["outlet"])} · {escape(q["app"])} · {q["day"]}</font>'
    return [Paragraph(f'“{escape(q["text"])}”{meta}', BODY), Spacer(1, 2.5)]


def _safety_cards(data):
    """A review that says the food made someone ill or was unsafe: always on top, in the customer's own words, with how many and where."""
    qs = data["safety"]
    if not qs:
        return []
    n, outlets = data["safety_count"], data["safety_outlets"]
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


def _table(rows, widths, extra=()):
    t = Table(rows, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
                           *extra]))
    return t


def _dish_section(data):
    """The dishes named in the week's low reviews and complaints, the most mentioned first."""
    both = data["has_complaints"]
    out = [Paragraph(f"Food items in trouble, last {data['dish_days']} days", H)]
    if data["dishes"]:
        head = ["Dish"] + (["Complaints"] if both else []) + ["1–2★ reviews", "Where"]
        rows = [[Paragraph(h, HEAD) for h in head]]
        for x in data["dishes"]:
            where = ", ".join(x["outlets"][:2]) + (f" +{len(x['outlets']) - 2}" if len(x["outlets"]) > 2 else "")
            rows.append([Paragraph(escape(x["name"]), BODY)] + ([str(x["complaints"])] if both else []) + [str(x["reviews"]), Paragraph(escape(where), BODY)])
        widths = [W * 0.44] + ([W * 0.12] if both else []) + [W * 0.14, W * (0.30 if both else 0.42)]
        out.append(_table(rows, widths, [("FONTNAME", (1, 1), (-2, -1), F), ("FONTSIZE", (1, 1), (-2, -1), 8.5), ("ALIGN", (1, 0), (-2, -1), "CENTER")]))
    else:
        out.append(Paragraph("No dish could be named from them.", SMALL))
    notes = [f"{data['dishes_more']} more dishes were mentioned"] if data["dishes_more"] else []
    none = ([f"{data['unnamed_reviews']} low review(s)"] if data["unnamed_reviews"] else []) + ([f"{data['unnamed_complaints']} complaint(s)"] if data["unnamed_complaints"] else [])
    notes += [f"{' and '.join(none)} did not say which dish"] if none else []
    if notes:
        out += [Spacer(1, 3), Paragraph(". ".join(notes) + ".", SMALL)]
    return out


def _review_cards(data):
    out = []
    for a in data["action"]:
        state = f'<font color="#12803F">replied</font>' if a["replied"] else f'<font color="#C4302B" name="{FB}">not replied yet</font>'
        t = Table([[[Paragraph(f'<font color="#C4302B" name="{FB}">{a["stars"]} ★</font>  {escape(a["outlet"])} · {escape(a["app"])} · {escape(a["author"])} · {state}', SMALL),
                     Paragraph(escape(a["text"]) or "<i>Rating only, no text</i>", BODY),
                     *([Paragraph(f'<font name="{FB}">Dish:</font> {escape(a["dishes"])}', BODY)] if a["dishes"] else
                       [Paragraph(f'Ordered: {escape(a["ordered"])}', SMALL)] if a["ordered"] else [])]]], colWidths=[W])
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


def _header(data):
    d = Drawing(W, 56)
    d.add(Rect(0, 0, W, 56, rx=10, ry=10, fillColor=NAVY, strokeColor=None))
    _text(d, 14, 32, data["brand"], 17, FB, colors.white)
    title = "Low reviews and complaints" if data["has_complaints"] else "Low reviews"
    _text(d, 14, 14, f"{title} · {data['day']:%A}, {data['day'].day} {data['day']:%b %Y}", 9, F, colors.HexColor("#C7D2E5"))
    _text(d, W - 14, 24, "SocialSpork", 10, FB, colors.HexColor("#8FC3EC"), "end")
    return d


def build_review_pdf(data: dict) -> bytes:
    story = [_header(data), Spacer(1, GAP), *_safety_cards(data), *_dish_section(data),
             Paragraph("Yesterday's 1–2★ reviews", H), *_review_cards(data)]
    if data["has_complaints"]:
        story += [Paragraph("Yesterday's complaints", H), _case_table(data["cases"])]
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
                      title=f"{data['brand']}: low reviews and complaints, {data['day']:%d %b %Y}").build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
