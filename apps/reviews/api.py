from datetime import date, timedelta

from django.db.models import Avg, Count, Q
from django.db.models.functions import Floor
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from apps.billing.access import require_module
from apps.outlets.access import get_brand, in_scope, is_staff, membership, outlet_ids, require_outlet_edit

from .models import Review, ReviewContact, ReviewContactView, ReviewReply
from .reply_access import modes_for
from .topics import TOPIC_LABELS, topic_filter, topic_sentiments

RATING_BANDS = {"neg": (1, 2), "mid": (3, 3), "pos": (4, 5)}


def can_contact(user) -> bool:
    """Reviewers' shared numbers: staff and the client's admins / managers (not view-only logins)."""
    m = membership(user)
    return is_staff(user) or bool(m and m.can_edit)


def _contact_hint(r: Review, allowed: bool) -> dict | None:
    c = getattr(r, "contact", None) if allowed else None
    return {"hint": c.hint} if c and c.shared and c.hint else None


def is_dine_in(r: Review) -> bool:
    """A Zomato review left after a visit, not a delivery: its full record (saved since we keep one) has no order ID.
    Older rows saved without the record, and other apps' reviews, count as not dine-in."""
    raw = r.raw if isinstance(r.raw, dict) else None
    return r.platform_id == "zomato" and bool(raw) and "review_info" in raw and not raw.get("order_id")


def _review_json(r: Review, allowed: bool = False, modes=None, complaints=None) -> dict:
    latest = r.replies.all()[0].body if r.replies.all() else None
    return {"complaints": (complaints or {}).get(r.id, []), "contact": _contact_hint(r, allowed), "dine_in": is_dine_in(r), "order_id": (r.raw or {}).get("order_id") if allowed and isinstance(r.raw, dict) else None,
            "id": r.id, "rating": float(r.rating) if r.rating is not None else None, "title": r.title,
            "body": r.body, "author_name": r.author_name, "reviewed_at": r.reviewed_at, "sentiment": r.sentiment,
            "reply_status": r.reply_status, "platform": r.platform_id, "outlet_id": r.outlet_id,
            "outlet_name": r.outlet.display_name, "latest_reply": latest, "queued": any(x.status == "approved" for x in r.replies.all()),
            "send_mode": ((modes or {}).get(str(r.outlet.zomato_id)) or "manual") if r.platform_id == "zomato" and r.reply_status != "replied"
            else "manual" if r.platform_id == "google" and r.reply_status != "replied" else None}


def _filtered(request, brand_id):
    """The reviews the list shows for these filters (the page and the Excel download share this)."""
    require_module(request.user, get_brand(request.user, brand_id), "reviews")
    qp = request.query_params
    qs = (in_scope(Review.objects.filter(outlet__brand_id=brand_id), request.user)
          .select_related("outlet__brand", "contact").prefetch_related("replies"))
    if outlet_ids(qp.get("outlet_id")):
        qs = qs.filter(outlet_id__in=outlet_ids(qp.get("outlet_id")))
    if qp.get("platform"):
        qs = qs.filter(platform_id=qp["platform"])
    if qp.get("start") and qp.get("end"):  # the same dates the summary above counts, so a number and the list under it agree
        qs = qs.filter(reviewed_at__date__range=(date.fromisoformat(qp["start"]), date.fromisoformat(qp["end"])))
    if qp.get("rating") in RATING_BANDS:
        lo, hi = RATING_BANDS[qp["rating"]]
        qs = qs.filter(rating__gte=lo, rating__lte=hi)
    if qp.get("reply_status"):
        qs = qs.filter(reply_status=qp["reply_status"])
    if qp.get("q"):
        qs = qs.filter(body__icontains=qp["q"])
    if qp.get("topic"):
        qs = topic_filter(qs, qp["topic"])  # sorted exactly as the counts above are, denials included
    if qp.get("contact") == "shared":
        qs = qs.filter(contact__shared=True)
    return qs, qp


@api_view(["GET"])
def brand_reviews(request, brand_id):
    qs, qp = _filtered(request, brand_id)
    offset, limit = int(qp.get("offset", 0)), min(int(qp.get("limit", 25)), 200)
    allowed = can_contact(request.user)
    page = list(qs[offset:offset + limit])
    modes = modes_for({r.outlet.zomato_id for r in page if r.platform_id == "zomato"})
    from apps.complaints.links import complaints_for_reviews

    complaints = complaints_for_reviews(request.user, get_brand(request.user, brand_id), page)  # a complaint on the same order, if the client has that page
    return Response([_review_json(r, allowed, modes, complaints) for r in page])


def _by_topic(qs) -> dict:
    """How many reviews touch each topic (and how many of those are 1-2 star), plus reviews with no text at all."""
    count, neg, no_text, other, other_neg = {}, {}, 0, 0, 0
    for body, rating, tags in qs.values_list("body", "rating", "topic_tags").iterator():
        if not (body or "").strip():
            no_text += 1
            continue
        found = topic_sentiments(body, rating, tags)
        if not found:
            other += 1
            other_neg += rating is not None and rating <= 2
        for t, low in found.items():
            count[t] = count.get(t, 0) + 1
            neg[t] = neg.get(t, 0) + low
    rows = [{"slug": t, "label": TOPIC_LABELS[t], "count": count.get(t, 0), "negative": neg.get(t, 0)} for t in TOPIC_LABELS]
    rows.append({"slug": "other", "label": "Other", "count": other, "negative": other_neg})
    return {"topics": rows, "no_text": no_text}


def _links(qs) -> list[dict]:
    """How often each rating band, topic, outlet and platform occur together, so the page can light up whatever is linked to a click.
    n counts topic mentions (a review about taste and price is in two rows); r counts each review once (only its first row), so
    rating bands, outlets and platforms add up to the reviews selected."""
    links = {}
    for body, rating, outlet, platform, tags in qs.values_list("body", "rating", "outlet_id", "platform_id", "topic_tags").iterator():
        band = "" if rating is None else "neg" if rating < 3 else "mid" if rating < 4 else "pos"
        found = list(topic_sentiments(body, rating, tags)) if (body or "").strip() else []
        for i, topic in enumerate(found or (["other"] if (body or "").strip() else [""])):
            c = links.setdefault((band, topic, outlet, platform), [0, 0])
            c[0] += 1
            c[1] += i == 0
    top = sorted(links.items(), key=lambda kv: -kv[1][0])[:800]
    return [{"band": b, "topic": t, "outlet": o, "platform": p, "n": n, "r": r} for (b, t, o, p), (n, r) in top]


@api_view(["GET"])
def reviews_summary(request, brand_id):
    require_module(request.user, get_brand(request.user, brand_id), "reviews")
    qp = request.query_params
    end = date.fromisoformat(qp["end"]) if qp.get("end") else date.today()
    start = date.fromisoformat(qp["start"]) if qp.get("start") else end - timedelta(days=29)
    qs = in_scope(Review.objects.filter(outlet__brand_id=brand_id, reviewed_at__date__range=(start, end)), request.user)
    if outlet_ids(qp.get("outlet_id")):
        qs = qs.filter(outlet_id__in=outlet_ids(qp.get("outlet_id")))
    if qp.get("platform"):
        qs = qs.filter(platform_id=qp["platform"])
    totals = qs.aggregate(total=Count("id"), avg_rating=Avg("rating"),
                          replied=Count("id", filter=Q(reply_status="replied")),
                          pending=Count("id", filter=Q(reply_status="pending")),
                          negative=Count("id", filter=Q(rating__lte=2)))
    totals["avg_rating"] = round(float(totals["avg_rating"]), 2) if totals["avg_rating"] is not None else None
    return Response({
        **totals,
        "by_topic": _by_topic(qs),
        "links": _links(qs),
        "by_rating": list(qs.annotate(stars=Floor("rating")).values("stars").annotate(count=Count("id")).order_by("-stars")),
        "by_platform": [{"platform": r["platform_id"], "count": r["count"],
                         "avg_rating": round(float(r["avg"]), 2) if r["avg"] is not None else None}
                        for r in qs.values("platform_id").annotate(count=Count("id"), avg=Avg("rating")).order_by("-count")],
        "by_outlet": [{"outlet_id": r["outlet_id"], "count": r["count"], "negative": r["negative"], "pending": r["pending"],
                       "avg_rating": round(float(r["avg"]), 2) if r["avg"] is not None else None}
                      for r in qs.values("outlet_id").annotate(count=Count("id"), avg=Avg("rating"),
                                                               negative=Count("id", filter=Q(rating__lte=2)),
                                                               pending=Count("id", filter=Q(reply_status="pending")))
                                                     .order_by("-negative", "-count")[:30]],
    })


@api_view(["POST"])
def create_reply(request, review_id):
    review = get_object_or_404(Review.objects.select_related("outlet"), pk=review_id)
    get_brand(request.user, review.outlet.brand_id)
    require_outlet_edit(request.user, review.outlet_id)
    body = (request.data.get("body") or "").strip()
    if not body:
        return Response({"detail": "Reply text is required"}, status=400)
    send = bool(request.data.get("send"))
    if send:  # queue it for the collector to post (anyone who can edit the outlet may; the admin table only controls automatic AI replies)
        if review.platform_id not in ("zomato", "google"):
            return Response({"detail": "Only Zomato and Google replies can be sent from here"}, status=400)
        if review.reply_status == "replied" or review.replies.filter(status__in=["approved", "published"]).exists():
            return Response({"detail": "This review already has a reply"}, status=409)
    reply = ReviewReply.objects.create(review=review, body=body, source=request.data.get("source", "manual"),
                                       status="approved" if send else "draft")
    if review.reply_status == "pending":
        review.reply_status = "drafted"
        review.save(update_fields=["reply_status", "updated_at"])
    result = {}
    if send and review.platform_id == "google":  # the collector posts Google replies (a few minutes), never this server
        result = {"sent": False, "queued": True, "error": ""}
    elif send:  # post it right now; if that is not possible it stays queued for the collector
        from .zomato_send import post_now

        result = post_now(review, reply)
        reply.refresh_from_db()
    return Response({"id": reply.id, "status": reply.status, "body": reply.body, **result}, status=201)


@api_view(["POST"])
def reveal_contact(request, review_id):
    """The full number behind a review's hint. Every reveal is logged."""
    from apps.integrations.crypto import decrypt

    review = get_object_or_404(in_scope(Review.objects.select_related("outlet"), request.user), pk=review_id)
    get_brand(request.user, review.outlet.brand_id)
    if not can_contact(request.user):
        return Response({"detail": "Your role can't see customer numbers."}, status=403)
    contact = ReviewContact.objects.filter(review=review, shared=True).exclude(phone_enc="").first()
    if not contact:
        return Response({"detail": "This customer hasn't shared a number."}, status=404)
    action = request.data.get("action") if request.data.get("action") in ("view", "whatsapp") else "view"
    ReviewContactView.objects.create(contact=contact, user=request.user, action=action)
    return Response({"phone": decrypt(contact.phone_enc)})


def _items_text(raw: dict) -> str:
    """What was ordered, as "2 x Burger, 1 x Fries": Swiggy keeps it in itemsInfo; Zomato's record is read for the usual names."""
    for key in ("itemsInfo", "order_items", "items", "order_details", "dishes"):
        v = raw.get(key)
        if isinstance(v, list) and v:
            out = []
            for i in v:
                if isinstance(i, dict):
                    name = i.get("name") or i.get("item_name") or i.get("dish_name") or ""
                    qty = i.get("quantity") or i.get("qty") or i.get("count")
                    if name:
                        out.append(f"{qty} x {name}" if qty else name)
                elif i:
                    out.append(str(i))
            if out:
                return ", ".join(out)
        elif isinstance(v, str) and v.strip():
            return v.strip()
    return ""


@api_view(["GET"])
def brand_reviews_xlsx(request, brand_id):
    """Every review matching the filters on the Reviews page (no paging), as Excel."""
    import io

    from django.http import HttpResponse
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    qs, _ = _filtered(request, brand_id)
    brand = get_brand(request.user, brand_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Reviews"
    heads = ["Date", "Outlet", "Platform", "Type", "Rating", "Title", "Review", "Customer", "Reply status", "Latest reply", "Order ID", "Order details"]
    ws.append(heads)
    for c in ws[1]:
        c.font = Font(bold=True)
    allowed = can_contact(request.user)
    from apps.complaints.links import review_order_id
    from apps.complaints.models import Complaint

    rows = list(qs.order_by("-reviewed_at")[:20000])
    orders = {review_order_id(r) for r in rows} - {""}
    from apps.orders.models import OrderLine

    lines = {}  # the order history (Zomato's reviews carry no dishes): every item of the order, by order number
    for plat, oid, name, qty in OrderLine.objects.filter(outlet__brand_id=brand_id, order_id__in=orders).order_by("id").values_list("platform_id", "order_id", "item_name", "quantity"):
        lines.setdefault((plat, oid), []).append(f"{qty} x {name}")
    from_complaints = {(c.platform_id, c.order_id): c.items for c in  # an order's dishes from its complaint, when the review's own record has none
                       in_scope(Complaint.objects.filter(outlet__brand_id=brand_id, order_id__in=orders).exclude(items=""), request.user)}
    for r in rows:
        latest = r.replies.all()[0].body if r.replies.all() else ""
        raw = r.raw if isinstance(r.raw, dict) else {}
        order_id = review_order_id(r)
        ws.append([r.reviewed_at.replace(tzinfo=None) if r.reviewed_at else None, r.outlet.display_name, r.platform_id,
                   "Dine-in" if is_dine_in(r) else "Delivery", float(r.rating) if r.rating is not None else None, r.title or "",
                   r.body or "", r.author_name or "", r.reply_status, latest, order_id if allowed else "",
                   (_items_text(raw) or ", ".join(lines.get((r.platform_id, order_id), [])) or from_complaints.get((r.platform_id, order_id), "")) if allowed else ""])
    for col, w in zip("ABCDEFGHIJKL", (18, 42, 10, 10, 8, 20, 70, 22, 14, 60, 18, 60)):
        ws.column_dimensions[col].width = w
    for row in ws.iter_rows(min_row=2):
        row[0].number_format = "dd mmm yyyy hh:mm"
        row[6].alignment = row[9].alignment = row[11].alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{brand.name} reviews.xlsx"'.replace("/", "-")
    return resp
