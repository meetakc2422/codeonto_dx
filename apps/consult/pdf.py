"""The owner's consultation as a PDF (A4 portrait): the same things as the owner page, in the same order, drawn in the style of the daily
review report. Takes a Consultation and draws what is stored on it; works out nothing of its own."""

import io
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Rect
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.alerts.review_pdf import AMBER, AMBER_BG, BODY, CARD, GREEN, GREEN_BG, H, MARGIN, RED, RED_BG, SMALL, W, _style, _text
from apps.metrics.report_pdf import F, FB, GREY, NAVY

from apps.alerts.notify import IST

from . import rules, service

EDGE = {"act": (RED, RED_BG), "watch": (AMBER, AMBER_BG), "good": (GREEN, GREEN_BG)}
LEVEL = {"act": "Act on this", "watch": "Keep an eye on it", "good": "Going well"}
MUTED = _style("muted", 7.5, F, GREY)
TITLE = _style("ct", 9.5, FB)


def _box(cells, edge=RED, fill=CARD):
    t = Table([[cells]], colWidths=[W])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), fill), ("LINEBEFORE", (0, 0), (0, -1), 4, edge), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    return [t, Spacer(1, 5)]


def _header(c):
    d = Drawing(W, 52)
    d.add(Rect(0, 0, W, 52, rx=10, ry=10, fillColor=NAVY, strokeColor=None))
    _text(d, 14, 29, c.client.name, 16, FB, colors.white)
    _text(d, 14, 12, f"Your SocialSpork consultation · {service._day(c.day)}", 9, F, colors.HexColor("#C7D2E5"))
    _text(d, W - 14, 22, "SocialSpork", 10, FB, colors.HexColor("#8FC3EC"), "end")
    return d


def _funnel(f):
    if not f or not f.get("lines"):
        return []
    cells = [Paragraph(escape(x), BODY) for x in f["lines"]]
    if f.get("note"):
        cells.append(Paragraph(escape(f["note"]), MUTED))
    out = [Paragraph("Your customers, last 4 weeks", H), *_box(cells, GREEN, GREEN_BG)]
    if f.get("leaks"):
        out.append(Paragraph("Where customers are lost", H))
        for x in f["leaks"]:
            cells = [Paragraph(f'<font name="{FB}">{escape(x["line"])}</font>', BODY)]
            cells += [Paragraph("• " + escape(e), BODY) for e in x["evidence"]] or [Paragraph("Nothing in our checks explains it yet: we can see where, not why.", MUTED)]
            out += _box(cells, RED, RED_BG)
    return out


def _plan(plan):
    if not plan:
        return []
    cells = [Paragraph(escape(plan["title"]), TITLE)] + [Paragraph(escape(x), BODY) for x in plan["lines"]]
    return [Paragraph("Your plan", H), *_box(cells, AMBER, AMBER_BG)]


def _finding(f):
    edge, fill = EDGE.get(f["level"], (RED, RED_BG))
    money = f'  <font color="#C4302B" name="{FB}">about {escape(rules.rs(f["rupees"]))} at stake</font>' if f.get("rupees") else ""
    also = f" The same at {f['more']} more outlet{'s' if f['more'] > 1 else ''}." if f.get("more") else ""
    action = f["action"][0].upper() + f["action"][1:] if f["action"] else ""
    cells = [Paragraph(f'<font name="{FB}">{escape(f["where"])}</font>  <font size="7.5" color="#6B7585">{escape(f["platform"].title())} · {LEVEL.get(f["level"], "")}</font>{money}', BODY),
             Paragraph(escape(f["problem"] + also), BODY), Paragraph(f'<font name="{FB}">{escape(f["when"])}:</font> {escape(action)}', BODY)]
    return _box(cells, edge, fill)


def build_consult_pdf(c) -> bytes:
    top = [f for f in c.findings if f.get("top")]
    url = service.link(c)
    listen = Paragraph(f'Listen to this in English or Hindi: <link href="{escape(url)}" color="#1D6FB8">{escape(url)}</link> '
                       f'(works until {service.expires_at(c).astimezone(IST):%-d %b}).', MUTED)
    story = [_header(c), Spacer(1, 8), Paragraph(escape(c.header), BODY), Spacer(1, 2), listen, *_funnel(c.funnel), *_plan(c.plan)]
    if top:
        story.append(Paragraph("Also today" if c.plan else "What to do today", H))
        for f in top:
            story += _finding(f)
    elif not c.plan and not (c.funnel or {}).get("lines"):
        story += _box([Paragraph(f'<font name="{FB}">Nothing to flag</font>', BODY), Paragraph("No outages, sold-out best sellers or missing menu photos.", BODY)], GREEN, GREEN_BG)
    if c.missing:
        story.append(Paragraph(f"Some figures were not in yet: {escape(c.missing)}.", MUTED))
    earlier = service.earlier_advice(c.client, c.day)
    if earlier:
        story.append(Paragraph("Earlier advice: did it work?", H))
        label = {"worked": "Worked", "not_yet": "Not yet"}
        for a in earlier:
            story.append(Paragraph(f'<font name="{FB}">{label.get(a.result, dict(a.RESULT).get(a.result, ""))}</font> · {escape(a.outlet.area or a.outlet.outlet_name)}: '
                                   f'{escape(a.action[0].upper() + a.action[1:])} <font color="#6B7585">{escape(a.result_text)}</font>', BODY))
            story.append(Spacer(1, 3))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(F, 7)
        canvas.setFillColor(GREY)
        canvas.drawString(MARGIN, 7 * mm, f"{c.client.name} · worked out from your Zomato and Swiggy figures")
        canvas.drawRightString(A4[0] - MARGIN, 7 * mm, f"Page {doc.page}")
        canvas.restoreState()

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=14 * mm,
                      title=f"{c.client.name}: consultation, {c.day:%d %b %Y}").build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()
