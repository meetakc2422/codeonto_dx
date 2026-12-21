"""The pitch report: a short PDF for a restaurant we'd like to work with, to open a conversation. It is sent to them, so it holds only
what can be counted on the delivery app: no score, no "needs work" flag, no promise of more orders."""

import io
from statistics import median
from urllib.parse import quote
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.alerts.review_pdf import CARD, H, LINE, MARGIN, W, _style
from apps.metrics.report_pdf import F, FB, FS, GREY, NAVY, RUPEE

from . import menu, menu_facts

TITLE = _style("pt", 16, FB)
BODY, MUTED = _style("pb", 9), _style("pm", 7.5, color=GREY)
CELL, BOLD, HEAD = _style("pc", 8), _style("pcb", 8, FS), _style("ph", 7.5, FS, colors.white)
EMAIL, SITE = "consult@socialspork.com", "app.socialspork.com/about"
WHATSAPP = ""  # our number with country code, digits only; when set, the QR opens a WhatsApp chat instead of an email
NAMES = 8    # dish names listed under a gap
SELLERS = 3  # dishes each restaurant is known for
MARKS = ("bestseller", "most ordered")
GAPS = (("has_photo", "without a photo"), ("desc", "without a description"), ("addon", "without add-ons"))


def money(v) -> str:
    return f"{RUPEE}{round(float(v)):,}" if v not in (None, "") else "–"


def sellers(items: list) -> list:
    """The dishes the app itself marks as selling: its bestseller marks first, else what people reorder most. Not sales figures."""
    own = menu_facts._own(items)
    marked = [i for i in own if any(m in str(t).lower() for t in i.get("tags") or [] for m in MARKS)]
    marked = marked or [i for i in own if i.get("reorder_score")]
    return sorted(marked, key=lambda i: (-(i.get("reorder_score") or 0), -(i.get("popularity") or 0)))[:SELLERS]


def monthly(orders: int) -> str:
    """"about 3,600 a month" from the rounded 12-month total."""
    if not orders:
        return ""
    each = orders / 12
    step = 100 if each >= 1000 else 10
    return f"about {max(step, round(each / step) * step):,} a month"


def _p(text, style=CELL):
    return Paragraph(escape(str(text)), style)


def _table(head: list, rows: list, widths: list, ours: bool = True):
    t = Table([[_p(h, HEAD) for h in head]] + rows, colWidths=[w * W for w in widths], repeatRows=1)
    look = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("LINEBELOW", (0, 1), (-1, -1), 0.5, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if ours and rows:
        look.append(("BACKGROUND", (0, 1), (-1, 1), CARD))  # the first row is theirs
    t.setStyle(TableStyle(look))
    return t


def contact(name: str) -> Table:
    """How to reach us: a QR that opens a message already naming their restaurant, and the same in words for those reading on their phone."""
    hello = f"Hello SocialSpork, I'd like to talk about {name}."
    link = f"https://wa.me/{WHATSAPP}?text={quote(hello)}" if WHATSAPP else f"mailto:{EMAIL}?subject={quote(name)}&body={quote(hello)}"
    code, size = QrCodeWidget(link, barLevel="M"), 78
    x0, y0, x1, y1 = code.getBounds()
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    d.add(code)
    a = lambda href, text: f'<a href="{escape(href)}" color="#1d4ed8">{escape(text)}</a>'
    words = [Paragraph("Would you like to go through this together?", _style("pa", 11, FB)), Spacer(1, 3),
             Paragraph("Scan the code, or reply to this message, and we'll set up a short call.", BODY), Spacer(1, 6)]
    if WHATSAPP:
        words.append(Paragraph(f"WhatsApp: {a(link, '+' + WHATSAPP)}", BODY))
    words += [Paragraph(f"Email: {a('mailto:' + EMAIL, EMAIL)}", BODY), Paragraph(f"About us: {a('https://' + SITE, SITE)}", BODY)]
    t = Table([[d, words]], colWidths=[size + 24, W - size - 24])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), CARD), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 12),
                           ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
    return t


def build(prospect, rivals: list, profile: dict) -> bytes:
    """prospect and rivals are MarketRestaurant rows with their menus read; profile is the app's info page (may be empty)."""
    everyone = [prospect, *rivals]
    facts = {r.res_id: menu_facts.facts(r.items) for r in everyone}
    orders = {r.res_id: (r.info or {}).get("orders_12m", "") for r in everyone}
    mine, items = facts[prospect.res_id], menu_facts._own(prospect.items)
    who = lambda r: _p("You" if r is prospect else r.name, BOLD)
    story = [_p(prospect.name, TITLE), _p(f"How your Zomato listing compares nearby · {timezone.localdate():%d %b %Y} · SocialSpork", MUTED), Spacer(1, 6)]

    from .leads_api import orders_number  # leads_api imports this module
    about = [", ".join(profile.get("cuisines") or []), profile.get("cost_text") or "", profile.get("address") or ""]
    story += [_p(x, BODY) for x in about if x]
    stand = []
    if prospect.rating is not None:
        stand.append(f"Rating {prospect.rating}")
    if orders[prospect.res_id]:
        stand.append(f"{orders[prospect.res_id]} orders in 12 months ({monthly(orders_number(orders[prospect.res_id]))})")
    if mine:
        stand.append(f"{mine['dishes']} dishes, middle dish price {money(mine['price'])}")
    story += [Paragraph("Where you stand", H), _p(" · ".join(stand) or "Zomato shows no figures for this listing yet.", BODY)]

    theirs = [facts[r.res_id] for r in rivals if facts[r.res_id]]
    if mine and theirs:
        prices = [f["price"] for f in theirs if f["price"]]
        usual = lambda k: round(100 * median(f[k] for f in theirs))
        story.append(_p(f"Around you, the typical restaurant in this list has photos on {usual('photo')}% of dishes (you: {round(100 * mine['photo'])}%), "
                        f"descriptions on {usual('desc')}% (you: {round(100 * mine['desc'])}%) and add-ons on {usual('addon')}% (you: {round(100 * mine['addon'])}%)."
                        + (f" Its middle dish price is {money(median(prices))} (you: {money(mine['price'])})." if prices else ""), BODY))

    pct = lambda f, k: f"{round(100 * f[k])}%" if f else "–"
    rows = [[who(r), _p(r.rating if r.rating is not None else "–"), _p(orders[r.res_id] or "–"), _p(facts[r.res_id]["dishes"] if facts[r.res_id] else "–"),
             _p(money(facts[r.res_id]["price"]) if facts[r.res_id] else "–"), _p(pct(facts[r.res_id], "photo")), _p(pct(facts[r.res_id], "desc")),
             _p(pct(facts[r.res_id], "addon"))] for r in everyone]
    story += [Paragraph("You and restaurants near you", H),
              _table(["Restaurant", "Rating", "Orders, 12 months", "Dishes", "Middle price", "With photo", "With description", "With add-ons"], rows,
                     [0.27, 0.08, 0.12, 0.08, 0.11, 0.1, 0.13, 0.11])]

    known = [[who(r), _p(", ".join(f"{i.get('name', '')} ({money(i.get('price'))})" for i in sellers(r.items)) or "–")] for r in everyone]
    story += [Paragraph("What each is known for", H), _table(["Restaurant", "Dishes the app marks as bestsellers or often reordered"], known, [0.27, 0.73])]

    gone = menu_facts.missing(prospect.items, [r.items for r in rivals])
    if gone:
        story += [Paragraph("Kinds of dish they sell that you don't", H)]
        story += [_p(f"{g['kind']}: {g['at']} of {len(rivals)} restaurants", BODY) for g in gone]

    offers = [[who(r), _p("; ".join(dict.fromkeys(o.get("text", "") for o in r.offers if o.get("text"))) or "None shown")] for r in everyone]
    story += [Paragraph("Offers running now", H), _table(["Restaurant", "Offers"], offers, [0.27, 0.73])]

    story.append(Paragraph("Gaps on your menu", H))
    found = False
    for key, label in GAPS:
        without = [i.get("name", "") for i in items if not (str(i.get(key) or "").strip() if key == "desc" else i.get(key))]
        if without:
            found = True
            more = f" and {len(without) - NAMES} more" if len(without) > NAMES else ""
            story.append(Paragraph(f'<font name="{FB}">{len(without)} of {len(items)} dishes {label}:</font> ' f"{escape(', '.join(without[:NAMES]))}{more}", BODY))
    if not found:
        story.append(_p("Every dish has a photo, a description and add-ons.", BODY))

    fixes = (menu.score(items, prospect.combos, "zomato") or {}).get("fixes", [])
    if fixes:
        story.append(Paragraph("What we would fix first", H))
        story += [Paragraph(f'<font name="{FB}">{n}. {escape(f["title"])}.</font> ' f"{escape(f['why'])}", BODY) for n, f in enumerate(fixes, 1)]

    story += [Spacer(1, 12), contact(prospect.name), Spacer(1, 6), _p("Counted from Zomato's customer app on the date above. Prices are list prices, offers are those shown to our app account, "
                               "and bestseller marks are not sales figures.", MUTED)]
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=MARGIN, bottomMargin=MARGIN,
                      title=f"{prospect.name}: SocialSpork").build(story)
    return out.getvalue()
