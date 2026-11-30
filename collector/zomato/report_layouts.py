"""The column headings of Zomato's payout report (Order Level sheet) as seen in the three layouts live in November 2026:
the 54-column older one, the 61-column one most outlets get, and the 61-column one with the long-distance fee.

Only used to notice change: a heading that is none of these is reported as a new column, and its values are kept with the order.
Headings are compared without their printed formula, e.g. 'Net order value [(1) + (2)]' is 'net order value'."""

import re

SEEN_HEADERS = [
    "S.no.",
    "Order ID",
    "Order date",
    "Week no.",
    "Res. name",
    "Res. ID",
    "Discount construct",
    "Mode of payment",
    "Order status (Delivered/ Cancelled/ Rejected)",
    "Cancellation policy (% Amount refunded back to restaurant partner)",
    "Cancellation/ Rejection reason",
    "Cancelled/ Rejected state (Order status at the time it was cancelled/ rejected)",
    "Order type",
    "Delivery state code",
    "Subtotal (items total)",
    "Packaging charge",
    "Delivery charge for restaurants on self logistics",
    "Restaurant discount (Promo)",
    "Restaurant discount (BOGO, Freebies, Gold, Brand pack & others)",
    "Brand pack subscription fee",
    "Delivery charge discount/ Relisting discount",
    "Total GST collected from customers",
    "Net order value [(1) + (2) + (3) - (4) - (5) + (6) - (7) + (8)]",
    "Commissionable value of Subtotal, excluding restuarant discounts [(1) - (4) - (5)]",
    "Commissionable value of Packaging charge",
    "Commissionable value of Total GST collected from customers",
    "Total commissionable value [(9) + (10) + (11)]",
    "Base service fee %",
    "Base service fee [(12)% * (B)]",
    "Actual order distance (km)",
    "Long distance enablement fee",
    "Discount on long distance enablement fee",
    "Discount on service fee due to 30% capping Service fees capped at 30% of commissionable value (B)",
    "Payment mechanism fee",
    "Service fee & payment mechanism fee [(13) + (15) - (16) - (17) + (18)]",
    "Taxes on service fee & payment mechanism fee [(C) * 18%]",
    "Applicable amount for TCS",
    "Applicable amount for 9(5)",
    "Tax collected at source",
    "TCS IGST amount",
    "TDS 194O amount",
    "GST paid by Zomato on behalf of restaurant - under section 9(5)",
    "GST to be paid by Restaurant partner to Govt.",
    "Government charges [(19) + (22) + (23) + (24) + (25)]",
    "Customer compensation/ recoupment",
    "Delivery charges recovery",
    "Amount received in cash (on self delivery orders)",
    "Credit note/ (Debit note) adjustment",
    "Promo recovery adjustment",
    "Extra inventory ads (order level deduction)",
    "Brand loyalty points redemption",
    "Express order fee",
    "Other order-level deductions [(27) + (28) + (29) + (30) + (31) + (32) + (33) + (34)]",
    "Net Deductions [(C) + (D) + (E)]",
    "Net Additions (cancellation refund for cancelled orders/ tip for kitchen staff for delivered orders)",
    "Order level Payout (A) - (F) + (G)",
    "Settlement status",
    "Settlement date",
    "Bank UTR",
    "Unsettled amount",
    "Customer ID",
    "Commissionable value of Subtotal, excluding restaurant discounts [(1) - (4) - (5)]",
    "Additional Service fee % based on distance",
    "Total service fee % [12+13]",
    "Total service fee [(14)% * (B)]",
    "Service fee & payment mechanism fee [(15) - (17) + (18)]",
    "Government charges [(19) + (22) + (23) + (24)+ (25)]",
    "S.No.",
    "Order Date",
    "Week No.",
    "Discount Construct",
    "Cancellation/ Rejection Reason",
    "Cancelled/ Rejected State (Order status at the time it was cancelled/ rejected)",
    "Delivery State code",
    "Restaurant discount [Promo]",
    "Restaurant Discount [BOGO, Freebies, Gold, Brand pack & others]",
    "Delivery charge discount / Relisting discount",
    "Commissionable value (excludes customer GST) [(A) + (7) - (8) - (6) - (3)]",
    "Service fees %",
    "Service fee [ (9) * (10) ]",
    "Service fee & payment mechanism fees [(11) + (12)]",
    "Taxes on service & payment mechanism fees (B) * 18%",
    "Government charges [(13) + (16) + (17) + (18) + (19)]",
    "Customer Compensation/Recoupment",
    "Delivery Charges Recovery",
    "Credit note/(Debit Note) adjustment",
    "Extra Inventory Ads and Misc. (order level deduction)",
    "Express Order Fee",
    "Other order-level deductions [(21) + (22) + (23) + (24) + (25) + (26) + (27) + (28)]",
    "Net Deductions (B) + (C) + (D)",
    "Net Additions (cancellation refund for cancelled orders/Tip for Kitchen Staff for delivered orders)",
    "Order level Payout (A) - (E) + (F)",
    "Unsettled Amount"
]


def norm(heading) -> str:
    """A heading without its formula, lower case, one line: so a rewording of the formula is not a new column."""
    text = re.sub(r"\s+", " ", str(heading or "").replace("\n", " ")).strip().lower()
    text = re.sub(r"\s*\[[^\]]*[\d+*%][^\]]*\]", "", text)         # '[(1) + (2)]', '[12+13]': a printed formula, not part of the name
    text = text.replace("[", "(").replace("]", ")")                    # '[Promo]' is part of the name
    text = re.sub(r"\s+\((?:\d+|[a-z])\)[\s\S]*$", "", text)       # ' (B) * 18%', ' (A) - (F) + (G)'
    return re.sub(r"\s+", " ", text).strip(" :,")


KNOWN = {norm(h) for h in SEEN_HEADERS}
