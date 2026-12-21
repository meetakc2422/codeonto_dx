"""The owner's consultation as a PDF (A4 portrait): the same things as the owner page, in the same order, drawn in the style of the daily
review report. Takes a Consultation and draws what is stored on it; works out nothing of its own."""

import io
import math
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Line, Polygon, Rect, Wedge
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.alerts.review_pdf import AMBER, AMBER_BG, BODY, CARD, GREEN, GREEN_BG, H, LINE, MARGIN, RED, RED_BG, SMALL, W, _card, _style, _text
from apps.metrics.report_pdf import BLUE, F, FB, FS, GREY, NAVY

from apps.alerts.notify import IST

from . import rules, service
from .funnel import _pct, big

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


def _rate_colour(rate, before):
    if rate is None or not before:
        return NAVY
    return RED if rate <= before * 0.9 else GREEN if rate >= before * 1.1 else NAVY


SHADES = ["#1B5FA8", "#2F7FD6", "#5B9FE3", "#8DBCEC"]


def _gauge(d, cx, cy, r, value, top, zones, title, sub):
    """A half-circle gauge: coloured zones, a needle at `value` (0 to `top`), the value in the middle, a title and a caption below."""
    prev = 0.0
    for end, colour in zones:
        d.add(Wedge(cx, cy, r, 180 - 180 * end, 180 - 180 * prev, radius1=r * 0.62, fillColor=colors.HexColor(colour), strokeColor=colors.white, strokeWidth=1))
        prev = end
    frac = min(max(value / top, 0), 1)
    ang = math.radians(180 - 180 * frac)
    d.add(Line(cx, cy, cx + (r - 2) * math.cos(ang), cy + (r - 2) * math.sin(ang), strokeColor=NAVY, strokeWidth=1.6))
    d.add(Wedge(cx, cy, 3.2, 0, 360, fillColor=NAVY, strokeColor=None))
    _text(d, cx, cy - 13, f"{_pct(value)}%", 11, FB, NAVY, "middle")
    _text(d, cx, cy + r + 6, title, 7.5, FB, NAVY, "middle")
    _text(d, cx, cy - 23, sub, 6.5, F, GREY, "middle")


def _funnel_card(app):
    """The funnel as a funnel: bars that narrow stage by stage, the share that goes on between them (red when it fell against the 4 weeks
    before, green when it rose), and gauges for discounts and ads."""
    st = app["stages"]
    h = 28 + len(st) * 28 + 8
    d = _card(W, h)
    _text(d, 10, h - 15, app["name"], 9.5, FB)
    gauges = []
    if app["discount"] is not None:
        gauges.append((app["discount"], 0.4, [(0.2, "#2E9E5B"), (0.5, "#E8910C"), (1.0, "#D64545")], "Discounts", "of order value"))
    if app["ads"]["split"]:
        gauges.append((app["ads"]["views"], 1.0, [(0.3, "#2E9E5B"), (0.6, "#E8910C"), (1.0, "#D64545")], "Views from ads", "depend on ads above 60%"))
    left_w = W * (0.62 if gauges else 0.95)
    maxw, minw = left_w - 96, (left_w - 96) * 0.34
    cx = 10 + maxw / 2
    for i, x in enumerate(st):
        y = h - 28 - (i + 1) * 28 + 8
        frac = (math.log10(max(x["count"], 1)) / math.log10(max(st[0]["count"], 10))) if st[0]["count"] > 1 else 1
        wd = minw + (maxw - minw) * max(0.0, min(1.0, frac))
        d.add(Rect(cx - wd / 2, y, wd, 22, rx=5, ry=5, fillColor=colors.HexColor(SHADES[min(i, 3)]), strokeColor=None))
        _text(d, cx, y + 8, f"{big(x['count'])}  {x['name']}", 8.5, FB, colors.white, "middle")
        if i:
            c = _rate_colour(x["rate"], x["before"])
            fill = RED_BG if c == RED else GREEN_BG if c == GREEN else CARD
            chip_x = 10 + maxw + 10
            d.add(Rect(chip_x, y + 20, 74, 16, rx=8, ry=8, fillColor=fill, strokeColor=LINE, strokeWidth=0.5))
            _text(d, chip_x + 6, y + 25, f"{'▼' if c == RED else '▲' if c == GREEN else '→'} {_pct(x['rate'])}%", 8, FB, c)
            if x["before"]:
                _text(d, chip_x + 68, y + 25.5, f"was {_pct(x['before'])}%", 6.3, F, GREY, "end")
    for i, (value, top, zones, title, sub) in enumerate(gauges):
        gx = left_w + 16 + (W - left_w - 16) * (i + 0.5) / len(gauges)
        _gauge(d, gx, h / 2 - 8, 28, value, top, zones, title, sub)
    return d


def _cost_card(app):
    """Where each ₹100 of order value goes: discounts, ads, and what is left, as one bar."""
    c = app["cost"]
    d = _card(W, 44)
    _text(d, 10, 30, "Where each ₹100 of orders goes", 8, FB)
    bar, y = W - 20, 8
    x = 10
    kept = max(0.0, 1 - c["discount"] - c["ads"])
    for name, share, colour in (("Discounts", c["discount"], AMBER), ("Ads", c["ads"], BLUE), ("Left for you", kept, GREEN)):
        wd = bar * min(share, 1)
        if wd > 0:
            d.add(Rect(x, y, wd, 14, fillColor=colour, strokeColor=None))
            if wd > 54:
                _text(d, x + wd / 2, y + 4.5, f"{name} {_pct(share)}", 7.5, FB, colors.white, "middle")
            elif wd > 16:
                _text(d, x + wd / 2, y + 4.5, f"{_pct(share)}", 7.5, FB, colors.white, "middle")
        x += wd
    return d


def _picture(f):
    """What is happening, drawn: no sentences."""
    out = []
    for app in f.get("apps") or []:
        out += [_funnel_card(app), Spacer(1, 4)]
        if app["cost"]:
            out += [_cost_card(app), Spacer(1, 4)]
        a = app["ads"]
        if not a["split"] and a["spend"] > 0:
            out.append(Paragraph(f"{escape(app['name'])}: spent {rules.rs(a['spend'])} on ads, but {escape(app['name'])} credits more to ads than it recorded in all, so we cannot say how much they brought.", MUTED))
        out.append(Spacer(1, 6))
    if f.get("note"):
        out.append(Paragraph(escape(f["note"]), MUTED))
    return out


KIND = {"slip": RED, "discount": AMBER, "ads": BLUE, "cost": AMBER}


def _actions(f):
    """What to do, in the order that matters: a numbered card each, with the headline first and the reason and the step small beneath."""
    out = []
    for i, x in enumerate(f.get("cards") or [], 1):
        colour = KIND.get(x["kind"], AMBER)
        badge = Drawing(24, 24)
        badge.add(Circle(12, 12, 11, fillColor=colour, strokeColor=None))
        _text(badge, 12, 8, str(i), 10, FB, colors.white, "middle")
        body = [Paragraph(f'<font name="{FB}" size="9.5">{escape(x["title"])}</font>  <font size="7.5" color="#6B7585">{escape(x["app"])}</font>', BODY),
                Paragraph(escape(x["why"]), BODY), Paragraph(f'<font name="{FB}">Do:</font> {escape(x["do"])}', BODY)]
        t = Table([[badge, body]], colWidths=[34, W - 34])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CARD), ("BOX", (0, 0), (-1, -1), 0.6, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (0, 0), 8),
                               ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 5), ("LINEBEFORE", (0, 0), (0, -1), 4, colour)]))
        out += [t, Spacer(1, 5)]
    return out


def _leaks(f):
    out = []
    for x in f.get("leaks") or []:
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
    f = c.funnel or {}
    story = [_header(c), Spacer(1, 8), Paragraph(escape(c.header), BODY), Spacer(1, 2), listen]
    if f.get("apps"):
        story += [Paragraph("What is happening", H), *_picture(f)]
    todo = bool(f.get("cards") or f.get("leaks") or c.plan)
    if todo or top:
        story.append(Paragraph("What to do", H))
    story += _actions(f)
    if f.get("leaks"):
        story += [Paragraph("Outlets to fix first", H), *_leaks(f)]
    story += _plan(c.plan)
    if top:
        story.append(Paragraph("Also today" if todo else "Today", H))
        for x in top:
            story += _finding(x)
    elif not c.plan and not f.get("apps"):
        story += _box([Paragraph(f'<font name="{FB}">Nothing to flag</font>', BODY), Paragraph("No sold-out best sellers or missing menu photos.", BODY)], GREEN, GREEN_BG)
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
