"""What each store actually kept per order, from the platforms' own payout statements.

Money for food and packaging, less restaurant discounts, platform fees, ads, taxes and other order charges. Two things are
left out so stores compare fairly: GST that is collected and paid straight on (it nets to nothing), and money in a statement
that is not about these orders (Hyperpure purchases, dining advances, amounts carried over from earlier weeks).
The store's own food and packaging cost is not known, so "kept" is not profit."""

import re

from rest_framework.decorators import api_view
from rest_framework.response import Response

from .ads import AD_SECTIONS, DISCOUNT_SECTIONS, _ad_lines
from .api import _filtered
from .lines import norm

SALES_SECTIONS = DISCOUNT_SECTIONS
FEE_SECTIONS = {"service_fee", "order_level_deductions", "total_fees"}
TAX_SECTIONS = {"tax_deductions", "tax_deductions_v2", "total_taxes"}
SUBTOTALS = re.compile(r"subtotal|net_payout")
OUTSIDE = re.compile(r"hyperpure|dineout|advance paid|previous week|past week|carried forward|cross restaurant|previous_settlements", re.I)
PARTS = ("sales", "discounts", "fees", "ads", "taxes", "other", "outside")


def split(cycle, ad_lines: set = frozenset()) -> dict:
    """One statement as signed amounts: sales positive, money taken negative."""
    out = dict.fromkeys(PARTS, 0.0)
    for s in cycle.breakdown or []:
        sid = s.get("id") or ""
        if SUBTOTALS.search(sid):
            continue
        for item in s.get("items") or [{"label": "", "value": s.get("value")}]:
            label = item.get("label") or ""
            try:
                value = float(item.get("value") or 0)
            except (TypeError, ValueError):
                continue
            if sid in AD_SECTIONS or (cycle.platform_id, sid, norm(label)) in ad_lines or "display ads" in label.lower():
                part = "ads"  # an earlier week's unpaid ads are still ad spend
            elif OUTSIDE.search(sid) or OUTSIDE.search(label):
                part = "outside"
            elif sid in TAX_SECTIONS or "gst collected" in label.lower():
                part = "taxes"
            elif "discount" in label.lower():
                part = "discounts"
            elif sid in SALES_SECTIONS:
                part = "sales"
            elif sid in FEE_SECTIONS and not re.search(r"penalty|compensation", label, re.I):
                part = "fees"
            else:
                part = "other"
            out[part] += value
    return out


@api_view(["GET"])
def kept_per_order(request, brand_id):
    qs, _ = _filtered(request, brand_id)
    ad_lines, stores = _ad_lines(), {}
    for c in qs.exclude(breakdown=[]).select_related("outlet"):
        row = stores.setdefault((c.outlet_id, c.platform_id), {
            "outlet_id": c.outlet_id, "outlet": c.outlet.area or c.outlet.outlet_name, "city": c.outlet.city, "platform": c.platform_id,
            "orders": 0, **dict.fromkeys(PARTS, 0.0)})
        row["orders"] += c.delivered_orders or c.order_count or 0
        for part, value in split(c, ad_lines).items():
            row[part] += value
    rows = []
    for row in stores.values():
        if not row["orders"] or row["sales"] <= 0:
            continue
        kept = sum(row[p] for p in PARTS if p != "outside")
        row.update({p: round(row[p], 2) for p in PARTS}, kept=round(kept, 2), kept_per_order=round(kept / row["orders"], 2),
                   kept_pct=round(100 * kept / row["sales"], 1))
        rows.append(row)
    rows.sort(key=lambda r: r["kept_pct"])  # the stores keeping the least first
    return Response({"rows": rows})
