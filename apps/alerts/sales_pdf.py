"""The evening sales report as a PDF that reads on a phone: the overall figures of each app, brand by brand when there are several, then
every outlet. Takes what internal_reports.pdf_data() collects and adds nothing of its own."""

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import KeepTogether, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.metrics.report_pdf import F, FB, FS, PLATFORM_COLOR, fmt, indian

from .review_pdf import BAD, INK, PANEL, RULE, SOFT, _p

MARGIN = 28
W = A4[0] - 2 * MARGIN
FIGS = [62, 42, 46, 46, 62, 42, 46, 50]
COLS = [W - sum(FIGS), *FIGS]  # name | Zomato sales, orders, AOV, rejected | Swiggy the same, cancelled
HEADS = ["Sales", "Orders", "AOV", "Rejected", "Net sales", "Orders", "AOV", "Cancelled"]


def _money(v):
    return "–" if v is None else fmt(v, "currency")


def _count(v):
    return "–" if v is None else indian(v)


def _figures(row, last=("", "")) -> list:
    out = []
    for p, extra in zip(("zomato", "swiggy"), last):
        c = row[p]
        out += [_money(c["sales"]), _count(c["orders"]), _money(c["aov"]), extra]
    return out


def _overall(items) -> Table:
    """The two apps side by side; their sales are different figures, so they are never added together."""
    cells = []
    for o in items:
        f, color = o["figures"], PLATFORM_COLOR[o["platform"]].hexval()[2:]
        head = f'<font name="{FB}" color="#{color}">{o["platform"].title()}</font>'
        if not f:
            cells.append([_p(head, 11), Spacer(1, 4), _p(escape(o["line"][0].upper() + o["line"][1:]), 9.5, color=SOFT)])
            continue
        small = [f"{indian(f['orders'])} orders", f"AOV {_money(f['aov'])}", f"{f['trading']} of {f['outlets']} outlets trading"]
        cells.append([_p(head, 11), Spacer(1, 3), _p(_money(f["sales"]), 20, FB, lead=25), Spacer(1, 2), _p(" · ".join(small), 9, color=SOFT)])
    t = Table([[cells[0], "", cells[1]]], colWidths=[(W - 12) / 2, 12, (W - 12) / 2])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), *[x for c in (0, 2) for x in (
        ("BACKGROUND", (c, 0), (c, 0), PANEL), ("LEFTPADDING", (c, 0), (c, 0), 12), ("RIGHTPADDING", (c, 0), (c, 0), 12),
        ("TOPPADDING", (c, 0), (c, 0), 9), ("BOTTOMPADDING", (c, 0), (c, 0), 11))]]))
    return t


def _table(first: str, rows: list, total: list | None) -> Table:
    """rows: [name, 8 figures, whether to redden the rejected / cancelled ones]. The two header rows repeat on every page."""
    data = [["", "Zomato", "", "", "", "Swiggy", "", "", ""], [first, *HEADS], *[[_p(escape(r[0]), 8.5, lead=10.5), *r[1]] for r in rows]]
    style = [("FONT", (0, 0), (-1, -1), F, 8.5), ("TEXTCOLOR", (0, 0), (-1, -1), INK), ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
             ("SPAN", (1, 0), (4, 0)), ("SPAN", (5, 0), (8, 0)), ("ALIGN", (1, 0), (-1, 0), "CENTER"), ("FONT", (0, 0), (-1, 0), FB, 9),
             ("TEXTCOLOR", (1, 0), (-1, 0), colors.white), ("BACKGROUND", (1, 0), (4, 0), PLATFORM_COLOR["zomato"]),
             ("BACKGROUND", (5, 0), (8, 0), PLATFORM_COLOR["swiggy"]),
             ("FONT", (0, 1), (-1, 1), FS, 7.5), ("TEXTCOLOR", (0, 1), (-1, 1), SOFT), ("BACKGROUND", (0, 1), (-1, 1), PANEL),
             ("LINEBELOW", (0, 2), (-1, -1), 0.5, RULE), ("LINEBEFORE", (5, 1), (5, -1), 0.5, RULE)]
    for i, r in enumerate(rows, 2):
        style += [("TEXTCOLOR", (c, i), (c, i), BAD) for c in (4, 8) if r[1][c - 1] not in ("", "–", "0", "0%")]
    if total:
        data.append(total)
        style += [("FONT", (0, -1), (-1, -1), FB, 8.5), ("BACKGROUND", (0, -1), (-1, -1), PANEL)]
    return Table(data, colWidths=COLS, repeatRows=2, style=TableStyle(style))


def _outlet(o) -> list:
    rejected = "–" if o["rejected"] is None else f"{o['rejected']:g}%"
    return [o["name"], _figures(o, (rejected, _count(o["cancelled"])))]


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont(F, 7.5)
    canvas.setFillColor(SOFT)
    canvas.drawString(MARGIN, 16, "SocialSpork")
    canvas.drawRightString(A4[0] - MARGIN, 16, f"Page {doc.page}")
    canvas.restoreState()


def build_sales_pdf(d: dict) -> bytes:
    story = [_p(f'<font name="{FB}">SocialSpork</font> <font color="#6B7280">· Sales so far today · {escape(d["when"])}</font>', 9.5), Spacer(1, 8),
             _p(escape(d["title"]), 19, FB, lead=23), Spacer(1, 10), _overall(d["overall"]), Spacer(1, 6), _p(escape(d["note"]), 8, color=SOFT)]
    many = len(d["brands"]) > 1
    if many:
        rows = [[f"{b['brand']} ({len(b['outlets'])})", _figures(b)] for b in d["brands"]]
        story += [Spacer(1, 14), _p("Brand-wise", 12, FB), Spacer(1, 5), _table("Brand (outlets)", rows, None), Spacer(1, 6)]
    for b in d["brands"]:
        n = len(b["outlets"])
        head = f'<font name="{FB}">{escape(b["brand"]) if many else "Outlet-wise"}</font> <font size="8.5" color="#6B7280">{n} outlet{"" if n == 1 else "s"}</font>'
        table = _table("Outlet", [_outlet(o) for o in b["outlets"]], ["Total", *_figures(b)])
        title = [Spacer(1, 14), _p(head, 12, spaceAfter=5, keepWithNext=1)]
        # a short brand stays on one page; a long one starts where it is, its heading kept with the first rows
        story += [KeepTogether([*title, table])] if n <= 12 else [*title, table]
    if not d["brands"]:
        story += [Spacer(1, 14), _p("No outlet figures have been read yet today.", 10, color=SOFT)]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=22, bottomMargin=30,
                      title=f"{d['title']}: sales so far today").build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out.getvalue()
