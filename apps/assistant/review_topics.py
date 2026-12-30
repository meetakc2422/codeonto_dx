"""What customers talk about most: every matching review counted by the dashboard's keyword topics (apps.reviews.topics).
Counting all of them is the point: a search only returns the closest few, so it cannot say what is most common."""
from datetime import date

from django.db.models import Q

from apps.reviews.models import Review
from apps.reviews.topics import TOPIC_LABELS, topics_of

LOW = 2            # stars at or below which a mention counts as a complaint (as on the dashboard)
EXAMPLES = 3
EXAMPLE_CHARS = 150


def top_topics(client_id, outlet_ids=None, brand: str = "", outlet: str = "", city: str = "", platform: str = "",
               start: str = "", end: str = "") -> dict:
    """client_id None = Compass staff (every client); outlet_ids = the only outlets this user may see (None = no limit).
    start/end are YYYY-MM-DD and inclusive; a badly written date raises ValueError."""
    qs = Review.objects.all()
    if client_id is None:
        qs = qs.filter(outlet__brand__client__is_demo=False)
    else:
        qs = qs.filter(outlet__brand__client_id=client_id)
    if outlet_ids is not None:
        qs = qs.filter(outlet_id__in=outlet_ids)
    if brand:
        qs = qs.filter(outlet__brand__name__icontains=brand)
    if outlet:
        qs = qs.filter(Q(outlet__area__icontains=outlet) | Q(outlet__outlet_name__icontains=outlet))
    if city:
        qs = qs.filter(outlet__city__icontains=city)
    if platform:
        qs = qs.filter(platform_id=platform.lower())
    if start:
        qs = qs.filter(reviewed_at__date__gte=date.fromisoformat(start))
    if end:
        qs = qs.filter(reviewed_at__date__lte=date.fromisoformat(end))

    total = with_text = no_topic = 0
    found = {slug: {"mentions": 0, "complaints": 0, "examples": []} for slug in TOPIC_LABELS}
    for body, rating in qs.order_by("-reviewed_at").values_list("body", "rating").iterator(chunk_size=2000):
        total += 1
        if not (body or "").strip():
            continue
        with_text += 1
        topics = topics_of(body)
        no_topic += not topics
        for slug in topics:
            t = found[slug]
            t["mentions"] += 1
            if rating is not None and rating <= LOW:
                t["complaints"] += 1
                if len(t["examples"]) < EXAMPLES:
                    t["examples"].append(" ".join(body.split())[:EXAMPLE_CHARS])
    rows = [{"topic": TOPIC_LABELS[slug], **t} for slug, t in found.items() if t["mentions"]]
    rows.sort(key=lambda r: (-r["mentions"], -r["complaints"]))
    return {"reviews": total, "with_text": with_text, "no_topic": no_topic, "topics": rows}
