"""A review and a complaint about the same order, joined on the order id (platform + order id).

Zomato keeps the order id inside the review's saved record; Swiggy's review is identified by its order id. Each side is
shown to a client only if the other page is open to them, and only for outlets their login can see."""

from collections import defaultdict

from django.db.models.fields.json import KeyTextTransform
from django.db.models import Q

from apps.billing.access import unlocked
from apps.outlets.access import in_scope, is_staff


def can_open(user, brand, module: str) -> bool:
    return is_staff(user) or unlocked(brand.client, module)


def review_order_id(review) -> str:
    """The order a review is about ("" for a Google review, a dine-in visit, or a row saved without its record)."""
    if review.platform_id == "swiggy":
        return str(review.external_review_id or "")
    raw = review.raw if isinstance(review.raw, dict) else {}
    oid = str(raw.get("order_id") or "").strip()
    return "" if oid in ("0", "none", "None") else oid


def complaints_for_reviews(user, brand, reviews) -> dict:
    """{review id: [the complaints on its order]}; empty when the client has no Complaints page."""
    from .models import Complaint

    if not can_open(user, brand, "tickets"):
        return {}
    wanted = defaultdict(list)
    for r in reviews:
        if oid := review_order_id(r):
            wanted[(r.platform_id, oid)].append(r.id)
    if not wanted:
        return {}
    rows = in_scope(Complaint.objects.filter(outlet__brand_id=brand.id, order_id__in={o for _, o in wanted}), user)
    out = defaultdict(list)
    for c in rows:
        for rid in wanted.get((c.platform_id, c.order_id), []):
            out[rid].append({"id": c.id, "issue_type": c.issue_type, "status": c.status, "platform_status": c.platform_status,
                             "refund_amount": float(c.refund_amount) if c.refund_amount is not None else None, "order_id": c.order_id})
    return out


def reviews_for_complaints(user, brand, complaints) -> dict:
    """{complaint id: the review of its order}; empty when the client has no Reviews page."""
    from apps.reviews.models import Review

    if not can_open(user, brand, "reviews"):
        return {}
    wanted = defaultdict(list)
    for c in complaints:
        if c.order_id:
            wanted[(c.platform_id, c.order_id)].append(c.id)
    if not wanted:
        return {}
    ids = {o for _, o in wanted}
    qs = (in_scope(Review.objects.filter(outlet__brand_id=brand.id), user)
          .annotate(zomato_order=KeyTextTransform("order_id", "raw"))
          .filter(Q(platform_id="swiggy", external_review_id__in=ids) | Q(platform_id="zomato", zomato_order__in=ids)))
    out = {}
    for r in qs:
        for cid in wanted.get((r.platform_id, review_order_id(r)), []):
            out[cid] = {"id": r.id, "rating": float(r.rating) if r.rating is not None else None, "body": (r.body or "")[:160],
                        "reply_status": r.reply_status, "reviewed_at": r.reviewed_at}
    return out
