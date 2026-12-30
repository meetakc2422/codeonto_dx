"""The payouts list as a PDF behind a 7-day link, for sending on WhatsApp or mail. Same filters as the list and the CSV.
Bank references (UTR) and our internal checks are left out: the link needs no login, so it can be forwarded to anyone."""

import io
from datetime import date, timedelta
from decimal import Decimal
from xml.sax.saxutils import escape

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.metrics import report_pdf as look
from apps.metrics.report import keep_shared_pdf
from apps.outlets.access import get_brand

from . import payout_pdf as paper
from .api import (HYPERPURE_NOTE, _analytics, _combine, _analytics_platform, _dec, _is_due, _is_paid,
                  _layout_key, _layouts, _listed, _pick_layout, _sales_base, _statement_groups, _without_hyperpure)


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


OUTLETS_PER_PAGE = 5


def analytics_pages(a: dict, basis: str, detail: bool) -> list[list[list[str]]]:
    """The analytics view cut into pages of a few outlets each: lines down the side, the total first, every figure with
    its share of net (or gross) sales, the same sums as on screen."""
    key = "gross_base" if basis == "gross" else "net_base"
    outlets = a["columns"]

    def cell(col, v):
        base = col[key]
        pct = f"  {100 * abs(v) / base:.2f}%" if base else ""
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


def build_analytics_pdf(title: str, name: str, period: str, a: dict, basis: str, detail: bool = True) -> bytes:
    """name: the brand. The total comes first when there is more than one outlet to add up."""
    sheets = []
    if len(a["columns"]) == 1:
        a = {**a, "total": a["columns"][0]}
    for n, rows in enumerate(analytics_pages(a, basis, detail)):
        single = len(a["columns"]) == 1
        cut = 2 if single else 1  # one outlet is its own total
        columns = [("", x, y) if x == "Total" and n == 0 and k == 0 and not single else (x, y.split(" ")[-1] if y else "-", "") for k, (x, y) in enumerate(zip(rows[0][cut:], rows[1][cut:]))]
        out = []
        for r in rows[2:]:
            kind = "orders" if r is rows[2] else "net" if r is rows[-1] else "item" if r[0].startswith("    ") else "section"
            out.append((kind, r[0].strip(), [tuple((v.split("  ") + [""])[:2]) for v in r[cut:]]))
        sheets.append(paper.Sheet(a["platform"], "Payout analytics", name, period, columns, out,
                                  f"Percentages are each line's share of {'gross' if basis == 'gross' else 'net'} sales."))
    return paper.build(title, sheets, upright=len(sheets) == 1 and len(sheets[0].columns) <= 4)


CYCLES_PER_PAGE = 5   # each with an amount and a % column, plus Combined
PORTRAIT_CYCLES = 3   # up to this many cycles an outlet, the page is upright and the text larger


def statement_pages(g: dict, basis: str | None = "net") -> list[dict]:
    """One outlet's statement cut into pages of a few cycles each, every line down the side, each cycle an amount and its share of net
    (or gross) sales. The last page also has the ticked cycles added up, when there is more than one. A line a cycle's statement doesn't have is
    a dash, as on screen."""
    cs, pages = g["cycles"], []
    base = {c.id: _sales_base(c, basis) for c in cs}

    def pct(v, of) -> str:
        return f"{100 * abs(v) / of:.2f}%" if of else ""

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
        rows.append(row(g.get("net_label", "Net payout"), {c.id: _dec(c.net_payout) for c in cs}, "net", base))
        pages.append({"cycles": part, "combined": combined, "rows": rows})
    return pages


def build_statement_pdf(title: str, name: str, period: str, groups: list[dict], basis: str | None = "net") -> bytes:
    """The statement view on paper: each outlet and platform starts a page, its payout cycles as columns. name: the brand
    (a group with its own "brand" shows that one)."""
    sheets = []
    for g in groups:
        o, cs, swiggy = g["outlet"], g["cycles"], g["platform"] == "swiggy"
        place = " | ".join(str(x) for x in (", ".join(x for x in (o.area or o.outlet_name, o.city) if x), o.swiggy_id if swiggy else o.zomato_id) if x)
        net_line = f"{'Swiggy' if swiggy else 'Zomato'}'s {'Total Customer Paid' if swiggy else 'Net order value'} line"
        note = f"Percentages are of gross sales: {net_line} plus the restaurant's discounts." if basis == "gross" else f"Percentages are of net sales: {net_line}."
        if g.get("net_label", "Net payout") != "Net payout":
            note += " " + HYPERPURE_NOTE.format(_rupees(-g["hyperpure"]))
        for page in statement_pages(g, basis):
            columns = [(c.status.title(), _day(c.start_date) + ("" if c.end_date == c.start_date else f" - {_day(c.end_date)}"), f"UTR {c.utr}" if c.utr else "no UTR yet") for c in page["cycles"]]
            columns += [(f"{len(cs)} payouts", "Combined", "")] if page["combined"] else []
            rows = [(kind, r[0], list(zip(r[1::2], r[2::2]))) for kind, r in page["rows"]]
            sheets.append(paper.Sheet(g["platform"], "Payout statement", f"{g.get('brand') or name} · {place}", period, columns, rows, note))
    return paper.build(title, sheets, upright=max(len(g["cycles"]) for g in groups) <= PORTRAIT_CYCLES)


def _dates(request) -> tuple[date, date]:
    qp = request.query_params
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    return date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29), end


@api_view(["GET"])
def payout_book_pdf(request, brand_id):
    """The statement view as a PDF to download, UTRs included. Same filters as the screen; ?cycles=1,2,3 keeps only the ticked cycles,
    ?hyperpure=0 leaves Hyperpure out, ?basis=gross takes the percentages of gross sales."""
    try:
        listed, (start, end) = _listed(request, brand_id), _dates(request)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    only = {int(x) for x in str(request.query_params.get("cycles") or "").split(",") if x.strip().isdigit()} or None
    groups = _without_hyperpure(request, _statement_groups((c for c, _ in listed), only))
    if not groups:
        return Response({"detail": "There are no payouts for these filters."}, status=400)
    brand = get_brand(request.user, brand_id)
    return _download(build_statement_pdf(f"{brand.name} - Payout statement", brand.name, _period(start, end), groups, request.query_params.get("basis")), brand, "statement", end)


def build_combined_pdf(title: str, name: str, period: str, per: list[dict], basis: str | None, only: str = "") -> bytes:
    """The combined statement on paper, a page for each app: every payout added up line by line, with its share of net or gross sales.
    per: api._combine(..., exact=True, shares=True). only: what narrows the payouts ("paid payouts"), said under the table."""
    key, sales, sheets = ("gross_base", "gross", []) if basis == "gross" else ("net_base", "net", [])
    for p in per:
        cell = lambda v, of: [(_rupees(v), f"{100 * abs(v) / of[key]:.2f}%" if of[key] else "")]
        count = lambda n, word: f"{look.indian(n)} {word}{'' if n == 1 else 's'}"
        rows = [("orders", "Total orders", [(look.indian(p["orders"]), "")])]
        for sec in p["sections"]:
            rows.append(("section", sec["label"], cell(sec["value"], sec)))
            rows += [("item", it["label"], cell(it["value"], sec)) for it in sec["items"]]
        rows += [("net", "Net payout", cell(p["net_payout"], p)), ("orders", "of which paid", [(_rupees(p["paid"]), "")]), ("orders", "of which to be paid", [(_rupees(p["to_be_paid"]), "")])]
        note = [f"Percentages are of {sales} sales{' (before the restaurant discounts)' if key == 'gross_base' else ''}."]
        if p["commissionable"] and p["platform"] == "zomato":
            note.append(f"The service fee is charged on a commissionable value of {_rupees(p['commissionable'])}.")
        if only:
            note.append(f"Only {only} are added up here.")
        sheets.append(paper.Sheet(p["platform"], "Combined statement", name, period, [(count(p["outlets"], "outlet"), count(p["payouts"], "payout"), "")], rows, " ".join(note)))
    return paper.build(title, sheets, upright=True)


@api_view(["GET"])
def payout_combined_pdf(request, brand_id):
    """The combined statement as a PDF to download. Same payouts as the screen; ?basis=gross takes the percentages of gross sales."""
    try:
        listed, (start, end) = _listed(request, brand_id), _dates(request)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    if not listed:
        return Response({"detail": "There are no payouts for these filters."}, status=400)
    brand, qp = get_brand(request.user, brand_id), request.query_params
    kind = {"paid": "paid payouts", "to_be_paid": "payouts still to be paid", "issues": "payouts to check"}.get(qp.get("status"), "payouts to check" if qp.get("issue") else "")
    only = f"{kind or 'payouts'} matching the search “{qp['q'].strip()}”" if (qp.get("q") or "").strip() else kind
    pdf = build_combined_pdf(f"{brand.name} - Combined statement", brand.name, _period(start, end), _combine((c for c, _ in listed), exact=True, shares=True), qp.get("basis"), only)
    return _download(pdf, brand, "combined-statement", end)


def _period(start: date, end: date) -> str:
    return f"{start:%d %b %Y} - {end:%d %b %Y}"


def _download(pdf: bytes, brand, what: str, end: date) -> HttpResponse:
    resp = HttpResponse(pdf, content_type="application/pdf")
    name = "".join(ch if ch.isascii() and ch.isalnum() else "-" for ch in brand.name.lower()).strip("-") or "brand"
    resp["Content-Disposition"] = f'attachment; filename="{name}-payout-{what}-{end:%Y-%m-%d}.pdf"'
    return resp


def _shown_analytics(request, cycles: list) -> tuple[list, dict]:
    """The payouts of the platform and statement layout the analytics view is showing, and their analytics."""
    platform = _analytics_platform(request, cycles)
    of_platform = [c for c in cycles if c.platform_id == platform]
    layout = _pick_layout(request, _layouts(of_platform))
    cycles = [c for c in of_platform if _layout_key(c) == layout]
    return cycles, _analytics(cycles, platform)


@api_view(["GET"])
def payout_analytics_pdf(request, brand_id):
    """The analytics view as a PDF to download, with every line. Same filters, platform and layout as the screen."""
    try:
        listed, (start, end) = _listed(request, brand_id), _dates(request)
    except ValueError:
        return Response({"detail": "Dates must look like 2026-11-20"}, status=400)
    if not listed:
        return Response({"detail": "There are no payouts for these filters."}, status=400)
    brand, (_, a) = get_brand(request.user, brand_id), _shown_analytics(request, [c for c, _ in listed])
    pdf = build_analytics_pdf(f"{brand.name} - Payout analytics", brand.name, _period(start, end), a, request.query_params.get("basis"))
    return _download(pdf, brand, f"analytics-{a['platform']}", end)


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
        cycles, a = _shown_analytics(request, cycles)
        title = f"{brand.name} - {'Swiggy' if a['platform'] == 'swiggy' else 'Zomato'} payout analytics - {period}"
        pdf = build_analytics_pdf(title, brand.name + (f" ({', '.join(narrowed)})" if narrowed else ""), _period(start, end), a, qp.get("basis"))  # always with the sub-lines, like the Excel
    else:
        title = f"{brand.name} - Payouts - {period}"
        pdf = build_pdf(title, subtitle, cycles)
    shared = keep_shared_pdf(pdf, f"{title}.pdf")
    from apps.alerts import opens
    opens.note_link(shared["path"], brand.id, "shared_payouts", created_by=request.user.get_username())
    return Response({**shared, "title": title, "name": f"{title}.pdf", "payouts": len(cycles)})
