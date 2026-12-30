"""The payouts list as a PDF behind a 7-day link, for sending on WhatsApp or mail. Same filters as the list and the CSV.
Bank references (UTR) and our internal checks are left out: the link needs no login, so it can be forwarded to anyone."""

import io
from datetime import date, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.metrics import report_pdf as look
from apps.metrics.report import keep_shared_pdf
from apps.outlets.access import get_brand

from .api import (CUSTOMER_PAID_SECTIONS, _analytics, _analytics_platform, _customer_paid, _dec, _is_due, _is_gross_section, _is_net_section, _is_paid,
                  _layout_key, _layouts, _listed, _margin, _pick_layout, _statement_groups)


def _rupees(v: Decimal) -> str:
    n = round(v)
    return f"{'-' if n < 0 else ''}{look.RUPEE}{look.indian(abs(n))}"  # -₹28,402, as on screen


def _day(d: date | None) -> str:
    return f"{d.day} {d:%b}" if d else "-"


def totals(cycles) -> dict:
    t = {"net": Decimal(0), "paid": Decimal(0), "due": Decimal(0), "orders": 0}
    for c in cycles:
        net = _dec(c.net_payout)
        t["net"] += net
        t["orders"] += c.order_count or 0
        if _is_paid(c.status):
            t["paid"] += net
        elif _is_due(c.status):
            t["due"] += net
    t["other"] = t["net"] - t["paid"] - t["due"]  # held, processing and the like: shown so the figures always add up
    return t


def build_pdf(title: str, subtitle: str, cycles: list) -> bytes:
    """`cycles` are PayoutCycle rows with their outlet."""
    head = ParagraphStyle("h", fontName=look.FB, fontSize=14, leading=18)
    small = ParagraphStyle("s", fontName=look.F, fontSize=8, leading=10)
    t = totals(cycles)
    figures = [f"Net payout {_rupees(t['net'])}", f"Paid {_rupees(t['paid'])}", f"To be paid {_rupees(t['due'])}"]
    if t["other"]:
        figures.append(f"Other status {_rupees(t['other'])}")
    figures.append(f"{look.indian(len(cycles))} payouts, {look.indian(t['orders'])} orders")
    rows = [["Outlet", "Platform", "Res ID", "Cycle", "Payout date", "Status", "Orders", "Net payout"]]
    for c in cycles:
        swiggy = c.platform_id == "swiggy"
        place = ", ".join(x for x in (c.outlet.area or c.outlet.outlet_name, c.outlet.city) if x)
        rows.append([Paragraph(escape(place), small), "Swiggy" if swiggy else "Zomato", (c.outlet.swiggy_id if swiggy else c.outlet.zomato_id) or "",
                     f"{_day(c.start_date)} - {_day(c.end_date)}", _day(c.payout_date), c.status.title(), look.indian(c.order_count or 0), _rupees(_dec(c.net_payout))])
    share = (0.30, 0.09, 0.10, 0.14, 0.10, 0.10, 0.07, 0.10)
    table = Table(rows, colWidths=[look.WIDTH * x for x in share], repeatRows=1)
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), look.F, 8), ("FONT", (0, 0), (-1, 0), look.FB, 8), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (6, 0), (7, -1), "RIGHT"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, look.RULE), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F2F4F8"))]))
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=look.PAGE, leftMargin=look.MARGIN, rightMargin=look.MARGIN, topMargin=look.MARGIN, bottomMargin=look.MARGIN, title=title)
    doc.build([Paragraph(escape(title), head), Paragraph(escape(subtitle), small), Spacer(1, 6),
               Paragraph(escape("   |   ".join(figures)), ParagraphStyle("f", fontName=look.FS, fontSize=10, leading=14)), Spacer(1, 8), table])
    return buf.getvalue()


OUTLETS_PER_PAGE = 6


def analytics_pages(a: dict, basis: str, detail: bool) -> list[list[list[str]]]:
    """The analytics view cut into pages of a few outlets each: lines down the side, the total first, every figure with
    its share of net (or gross) sales, the same sums as on screen."""
    key = "gross_base" if basis == "gross" else "net_base"
    outlets = a["columns"]

    def cell(col, v):
        base = col[key]
        pct = f"  {100 * abs(v) / base:.0f}%" if base else ""
        return f"{_rupees(Decimal(str(v)))}{pct}"

    pages = []
    for i in range(0, len(outlets), OUTLETS_PER_PAGE):
        cols = [a["total"], *outlets[i:i + OUTLETS_PER_PAGE]] if i == 0 else outlets[i:i + OUTLETS_PER_PAGE]
        rows = [["Metrics", *(c["name"] for c in cols)], ["", *(" ".join(x for x in (c["city"], str(c["res_id"] or "")) if x) for c in cols)],
                ["Total orders", *(look.indian(c["orders"]) for c in cols)]]
        for sec in a["sections"]:
            empty = {"value": 0, "items": {}}
            rows.append([sec["label"], *(cell(c, c["values"].get(sec["id"], empty)["value"]) for c in cols)])
            if detail:
                for label in sec["items"]:
                    if any(c["values"].get(sec["id"], empty)["items"].get(label) for c in [a["total"], *outlets]):
                        rows.append([f"    {label}", *(cell(c, c["values"].get(sec["id"], empty)["items"].get(label, 0)) for c in cols)])
        rows.append(["Net payout", *(cell(c, c["net_payout"]) for c in cols)])
        pages.append(rows)
    return pages


def build_analytics_pdf(title: str, subtitle: str, a: dict, basis: str, detail: bool) -> bytes:
    head = ParagraphStyle("h", fontName=look.FB, fontSize=14, leading=18)
    small = ParagraphStyle("s", fontName=look.F, fontSize=8, leading=10)
    cell = ParagraphStyle("c", fontName=look.F, fontSize=7, leading=8.5)
    story = []
    for n, rows in enumerate(analytics_pages(a, basis, detail)):
        width = len(rows[0]) - 1
        body = [[Paragraph(escape(x), cell) for x in rows[0]], [Paragraph(escape(x), cell) for x in rows[1]]]
        body += [[Paragraph(escape(r[0]).replace("    ", "&nbsp;" * 4), cell), *r[1:]] for r in rows[2:]]
        # the label column, then up to seven figure columns (the first page also carries the total) of the same width
        sub = [("TEXTCOLOR", (0, i), (-1, i), colors.HexColor("#5B6473")) for i, r in enumerate(rows) if r[0].startswith("    ")]
        body = [[Paragraph(f'<font color="#5B6473">{b[0].text}</font>', cell), *b[1:]] if r[0].startswith("    ") else b for r, b in zip(rows, body)]
        table = Table(body, colWidths=[look.WIDTH * 0.23] + [look.WIDTH * 0.11] * width, repeatRows=2, hAlign="LEFT")
        table.setStyle(TableStyle(sub + [
            ("FONT", (0, 2), (-1, -1), look.F, 7), ("FONT", (0, -1), (-1, -1), look.FB, 7), ("ALIGN", (1, 2), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 2), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 2), (-1, -1), 1.5),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, look.RULE), ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#F2F4F8"))]))
        story += ([PageBreak()] if n else []) + [Paragraph(escape(title), head), Paragraph(escape(subtitle), small), Spacer(1, 6), table]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=look.PAGE, leftMargin=look.MARGIN, rightMargin=look.MARGIN, topMargin=look.MARGIN, bottomMargin=look.MARGIN, title=title).build(story)
    return buf.getvalue()


CYCLES_PER_PAGE = 5   # each with an amount and a % column, plus Combined
PORTRAIT_CYCLES = 3   # up to this many cycles an outlet, the page is upright and the text larger


def _net_sales(c) -> Decimal | None:
    """What the analytics view takes as net sales: the statement's net order value, for Swiggy what customers paid."""
    secs = [{"id": s.get("id") or "", "label": s.get("label") or "", "value": s.get("value")} for s in c.breakdown or []]
    sec = next((s for s in secs if _is_net_section(s)), None) or next((s for s in secs if s["id"] in CUSTOMER_PAID_SECTIONS or _is_gross_section(s)), None)
    return abs(_dec(sec["value"])) or None if sec else None


def statement_pages(g: dict) -> list[dict]:
    """One outlet's statement cut into pages of a few cycles each, every line down the side, each cycle an amount and its share of net
    sales. The last page also has the ticked cycles added up, when there is more than one. A line a cycle's statement doesn't have is
    a dash, as on screen."""
    cs, pages = g["cycles"], []
    base = {c.id: _net_sales(c) for c in cs}

    def pct(v, of) -> str:
        return f"{100 * abs(v) / of:.1f}%" if of else ""

    for i in range(0, len(cs), CYCLES_PER_PAGE):
        part = cs[i:i + CYCLES_PER_PAGE]
        combined = len(cs) > 1 and i + CYCLES_PER_PAGE >= len(cs)

        def row(label, vals, kind, of):
            """of: the cycles whose statement has this section. Only their net sales count for the combined share, as the apps change their layouts."""
            out = [label]
            for c in part:
                v = vals.get(c.id)
                out += ["-", ""] if v is None else [_rupees(v), pct(v, base[c.id])]
            if combined:
                total, bases = sum(vals.values(), Decimal(0)), [base[x] for x in of]
                out += [_rupees(total), pct(total, sum(bases, Decimal(0)) if bases and all(bases) else None)]
            return kind, out

        rows = [("orders", ["Total orders", *(x for c in part for x in (look.indian(c.order_count or 0), "")),
                            *([look.indian(sum(c.order_count or 0 for c in cs)), ""] if combined else [])])]
        for sec in g["rows"].values():
            rows.append(row(sec["label"], sec["values"], "section", sec["values"]))
            rows += [row(label, vals, "item", sec["values"]) for label, vals in sec["items"].items() if any(vals.values())]
        rows.append(row("Net payout", {c.id: _dec(c.net_payout) for c in cs}, "net", base))
        pages.append({"cycles": part, "combined": combined, "rows": rows})
    return pages


def build_statement_pdf(title: str, subtitle: str, groups: list[dict]) -> bytes:
    """The statement view on paper: each outlet and platform starts a page, its payout cycles as columns. The table fills the page: the
    fewer the columns and lines, the larger the text."""
    upright = max(len(g["cycles"]) for g in groups) <= PORTRAIT_CYCLES
    page_size = (look.PAGE[1], look.PAGE[0]) if upright else look.PAGE
    width, room = page_size[0] - 2 * look.MARGIN, page_size[1] - 2 * look.MARGIN - (165 if upright else 145)  # room: what the headings and the note leave
    grey = "#5B6473"
    head = ParagraphStyle("h", fontName=look.FB, fontSize=16 if upright else 14, leading=21 if upright else 18)
    small = ParagraphStyle("s", fontName=look.F, fontSize=9 if upright else 8, leading=12, textColor=colors.HexColor(grey))
    outlet = ParagraphStyle("o", fontName=look.FS, fontSize=12 if upright else 10, leading=16 if upright else 14)
    story = []
    for g in groups:
        o, cs, swiggy = g["outlet"], g["cycles"], g["platform"] == "swiggy"
        net, paid = sum((_dec(c.net_payout) for c in cs), Decimal(0)), sum((_customer_paid(c) for c in cs), Decimal(0))
        margin = _margin(net, paid)
        place = "  |  ".join(str(x) for x in (", ".join(x for x in (o.area or o.outlet_name, o.city) if x), "Swiggy" if swiggy else "Zomato",
                                              o.swiggy_id if swiggy else o.zomato_id) if x)
        figures = f"{len(cs)} payout{'' if len(cs) == 1 else 's'}, net payout {_rupees(net)}" + ("" if margin is None else f", {margin:.2f}% margin")
        for page in statement_pages(g):
            columns = len(page["cycles"]) + page["combined"]
            line = min(24, room / (len(page["rows"]) + 2))  # the height of a row
            while True:  # long line names wrap, so the table is measured and made a little smaller until it fits the page
                size = max(6, min({1: 10.5, 2: 9.5, 3: 8.5, 4: 7.5}.get(columns, 7.5), line * 0.55))
                pad = max(0.8, (line - size * 1.2) / 2)
                cell = ParagraphStyle("c", fontName=look.F, fontSize=size, leading=size * 1.2)
                strong = ParagraphStyle("b", parent=cell, fontName=look.FB)
                item = ParagraphStyle("i", parent=cell, leftIndent=size * 1.2, textColor=colors.HexColor(grey))
                top = ParagraphStyle("t", parent=cell, alignment=2, fontSize=max(6.5, size - 0.5), leading=max(6.5, size - 0.5) * 1.3)
                note = ParagraphStyle("n", parent=top, textColor=colors.HexColor(grey), fontSize=max(6, size - 2), leading=max(6, size - 2) * 1.25)
                header = [Paragraph("Particulars", strong)]
                for c in page["cycles"]:
                    m = _margin(_dec(c.net_payout), _customer_paid(c))
                    header += [Paragraph(f'<font name="{look.FB}">{_day(c.start_date)}{"" if c.end_date == c.start_date else " - " + _day(c.end_date)}</font><br/>{escape(c.status.title())}{"" if m is None else f", {m:.2f}%"}'
                                         f'<br/><font size="{max(6, size - 2.5)}" color="{grey}">{"UTR " + escape(c.utr) if c.utr else "no UTR yet"}</font>', top), ""]
                if page["combined"]:
                    header += [Paragraph(f'<font name="{look.FB}">Combined</font><br/>{len(cs)} payouts{"" if margin is None else f", {margin:.2f}%"}', top), ""]
                body, style = [header, ["", *([Paragraph("Amount", note), Paragraph("% of net sales" if columns < 4 else "% net sales", note)] * columns)]], []
                for n, (kind, r) in enumerate(page["rows"], 2):
                    body.append([Paragraph(escape(r[0]), {"section": strong, "net": strong, "item": item}.get(kind, cell)), *r[1:]])
                    if kind in ("section", "net"):
                        style.append(("FONT", (1, n), (-1, n), look.FB, size))
                    if kind == "section":
                        style.append(("LINEABOVE", (0, n), (-1, n), 0.4, look.RULE))
                    if kind == "item":
                        style.append(("TEXTCOLOR", (1, n), (-1, n), colors.HexColor(grey)))
                    if kind == "net":
                        style += [("BACKGROUND", (0, n), (-1, n), colors.HexColor("#E8EEF6")), ("LINEABOVE", (0, n), (-1, n), 0.8, look.RULE)]
                if page["combined"]:
                    style.append(("BACKGROUND", (-2, 2), (-1, -2), colors.HexColor("#F2F4F8")))
                label = width * {1: 0.52, 2: 0.40, 3: 0.31}.get(columns, 0.24 if columns > 4 else 0.26)
                each = (width - label) / columns
                table = Table(body, colWidths=[label] + [each * 0.58, each * 0.42] * columns, repeatRows=2, hAlign="LEFT")
                table.setStyle(TableStyle([
                    ("FONT", (1, 2), (-1, -1), look.F, size), ("LEADING", (1, 2), (-1, -1), size * 1.2), ("ALIGN", (1, 0), (-1, -1), "RIGHT"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    *(("SPAN", (1 + 2 * k, 0), (2 + 2 * k, 0)) for k in range(columns)), ("SPAN", (0, 0), (0, 1)),
                    *(("LEFTPADDING", (1 + k, 1), (1 + k, -1), 1) for k in range(2 * columns)), ("BOTTOMPADDING", (0, 1), (-1, 1), 4), ("TOPPADDING", (0, 1), (-1, 1), 0),
                    ("TOPPADDING", (0, 2), (-1, -1), pad), ("BOTTOMPADDING", (0, 2), (-1, -1), pad), ("BACKGROUND", (0, 0), (-1, 1), colors.HexColor("#E8EEF6")), *style]))
                if line <= 8 or table.wrap(width, room)[1] <= room:
                    break
                line *= 0.95
            what = "Total Customer Paid" if swiggy else "Net order value"
            story += ([PageBreak()] if story else []) + [Paragraph(escape(title), head), Paragraph(escape(subtitle), small), Spacer(1, 6),
                                                          Paragraph(escape(place), outlet), Paragraph(escape(figures), small), Spacer(1, 6), table, Spacer(1, 5),
                                                          Paragraph(f"Net sales is {'Swiggy' if swiggy else 'Zomato'}'s {what} line.", small)]

    def number(canvas, doc):
        canvas.saveState()
        canvas.setFont(look.F, 7)
        canvas.setFillColor(colors.HexColor(grey))
        canvas.drawRightString(page_size[0] - look.MARGIN, 12, f"Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=page_size, leftMargin=look.MARGIN, rightMargin=look.MARGIN, topMargin=look.MARGIN, bottomMargin=look.MARGIN,
                      title=title).build(story, onFirstPage=number, onLaterPages=number)
    return buf.getvalue()


def _dates(request) -> tuple[date, date]:
    qp = request.query_params
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    return date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29), end


@api_view(["GET"])
def payout_book_pdf(request, brand_id):
    """The statement view as a PDF to download, UTRs included. Same filters as the screen; ?cycles=1,2,3 keeps only the ticked cycles."""
    try:
        listed, (start, end) = _listed(request, brand_id), _dates(request)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    only = {int(x) for x in str(request.query_params.get("cycles") or "").split(",") if x.strip().isdigit()} or None
    groups = _statement_groups((c for c, _ in listed), only)
    if not groups:
        return Response({"detail": "There are no payouts for these filters."}, status=400)
    brand = get_brand(request.user, brand_id)
    pdf = build_statement_pdf(f"{brand.name} - Payout statement", f"Payout cycles ending {_day(start)} {start.year} to {_day(end)} {end.year}", groups)
    resp = HttpResponse(pdf, content_type="application/pdf")
    name = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in brand.name.lower()).strip("-") or "brand"
    resp["Content-Disposition"] = f'attachment; filename="{name}-payout-statement-{end:%Y-%m-%d}.pdf"'
    return resp


@api_view(["POST"])
def payout_share(request, brand_id):
    try:
        analytics = request.query_params.get("view") == "analytics"
        rows = _listed(request, brand_id, light=not analytics)
        start, end = _dates(request)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    if not rows:
        return Response({"detail": "There are no payouts to share for these filters."}, status=400)
    brand = get_brand(request.user, brand_id)
    period = f"{_day(start)} to {_day(end)} {end.year}"
    qp = request.query_params
    narrowed = [x for x in ({"zomato": "Zomato only", "swiggy": "Swiggy only"}.get(qp.get("platform")), "selected outlets" if qp.get("outlet_id") else None,
                            {"paid": "paid only", "to_be_paid": "to be paid only", "issues": "payouts being checked only"}.get(qp.get("status")),
                            "filtered list" if qp.get("issue") or qp.get("q") else None) if x]
    subtitle = f"Payout cycles ending {period}" + (f" ({', '.join(narrowed)})" if narrowed else "")
    cycles = [c for c, _ in rows]
    if analytics:  # the same platform and statement layout the analytics view is showing
        platform = _analytics_platform(request, cycles)
        of_platform = [c for c in cycles if c.platform_id == platform]
        layout = _pick_layout(request, _layouts(of_platform))
        cycles = [c for c in of_platform if _layout_key(c) == layout]
        basis, name = qp.get("basis"), "Swiggy" if platform == "swiggy" else "Zomato"
        title = f"{brand.name} - {name} payout analytics - {period}"
        subtitle += f". Percentages are of {'gross' if basis == 'gross' else 'net'} sales."
        pdf = build_analytics_pdf(title, subtitle, _analytics(cycles, platform), basis, True)  # always with the sub-lines, like the Excel
    else:
        title = f"{brand.name} - Payouts - {period}"
        pdf = build_pdf(title, subtitle, cycles)
    shared = keep_shared_pdf(pdf, f"{title}.pdf")
    from apps.alerts import opens
    opens.note_link(shared["path"], brand.id, "shared_payouts", created_by=request.user.get_username())
    return Response({**shared, "title": title, "name": f"{title}.pdf", "payouts": len(cycles)})
