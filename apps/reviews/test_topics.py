from django.test import SimpleTestCase, TestCase

from .topics import TOPIC_LABELS, topic_filter, topics_of

CASES = [
    # a denied problem is not the topic
    ("Food was not cold at all, very hot", []),
    ("Beautiful vibes and scenery. Food was delicious and we have no complaints!", []),
    ("never late, always on time", []),
    ("khana thanda nahi tha", []),
    ("Great chicken burgers. Also, the meat is never stale", []),
    ("this place has never disappointed me", []),
    ("nothing was missing", []),
    ("no hair or anything, very clean", []),
    # denying these is still a complaint about the topic
    ("not tasty", ["taste"]),
    ("no taste at all", ["taste"]),
    ("the taste was not good", ["taste"]),
    ("not worth the money", ["price"]),
    ("not helpful at all", ["service"]),
    ("not up to the standard", ["quality"]),
    ("sprite was not cold", ["cold"]),
    ("not even chilled atleast not even cold", ["cold"]),
    ("I have never been disappointed so much in a burger", ["quality"]),
    # plain mentions, English and Hinglish
    ("food was cold", ["cold"]),
    ("delivery was late and cold", ["cold", "service"]),
    ("found a hair in the burger", ["food_safety"]),
    ("bht thanda tha n maza nhi aaya", ["cold"]),
    ("Bht hi jada bekar hai badbu ari thi", ["freshness", "quality"]),
    ("totally black like jala hua", ["cooking"]),
    ("Did not receive fries", ["items"]),
    ("Did not get the sauce", ["items"]),
    ("The fries did not get cooked at all it was raw", ["cooking"]),
    ("fries nahi mila", ["items"]),
]


class TopicsTests(SimpleTestCase):
    def test_sentences(self):
        for text, want in CASES:
            with self.subTest(text=text):
                self.assertEqual(topics_of(text), want)


class TopicFilterTests(TestCase):
    """The list under a topic shows exactly the reviews its count counted."""

    def test_filter_matches_counts(self):
        from datetime import datetime, timezone
        from apps.masters.models import Industry, Platform
        from apps.outlets.models import Brand, BrandOutlet, Client
        from .models import Review
        client = Client.objects.create(name="C")
        brand = Brand.objects.create(client=client, name="B", industry=Industry.objects.first())
        outlet = BrandOutlet.objects.create(brand=brand, outlet_name="O")
        zomato = Platform.objects.get(pk="zomato")
        for i, (text, _) in enumerate(CASES + [("lovely evening", [])]):
            Review.objects.create(outlet=outlet, platform=zomato, external_review_id=str(i), body=text, rating=3,
                                  reviewed_at=datetime(2026, 11, 1, tzinfo=timezone.utc))
        qs = Review.objects.all()
        for slug in list(TOPIC_LABELS) + ["other"]:
            want = {r.body for r in qs if (slug in topics_of(r.body)) or (slug == "other" and not topics_of(r.body))}
            with self.subTest(slug=slug):
                self.assertEqual({r.body for r in topic_filter(qs, slug)}, want)
        self.assertFalse(topic_filter(qs, "nonsense").exists())

    def test_review_list_filters_by_topic(self):
        """The Overview's review alerts open the list filtered by topic: the list pre-loads replies, which once broke the filter."""
        from datetime import datetime, timezone
        from django.contrib.auth import get_user_model
        from rest_framework.test import APIClient
        from apps.masters.models import Industry, Platform
        from apps.outlets.models import Brand, BrandOutlet, Client, ClientUser
        from .models import Review
        client = Client.objects.create(name="C")
        brand = Brand.objects.create(client=client, name="B", industry=Industry.objects.get(code="restaurant"))
        outlet = BrandOutlet.objects.create(brand=brand, outlet_name="O")
        for i, text in enumerate(["found a hair in the biryani", "tasty and quick", "lovely evening"]):
            Review.objects.create(outlet=outlet, platform=Platform.objects.get(pk="zomato"), external_review_id=str(i), body=text, rating=1,
                                  reviewed_at=datetime.now(timezone.utc))
        user = get_user_model().objects.create_user("owner", password="x")
        ClientUser.objects.create(user=user, client=client, role="admin")
        api = APIClient()
        api.force_login(user)
        for topic, want in (("food_safety", ["found a hair in the biryani"]), ("other", ["lovely evening"])):
            r = api.get(f"/api/brands/{brand.pk}/reviews", {"topic": topic, "rating": "neg", "status": "pending"})
            self.assertEqual(r.status_code, 200, r.content[:300])
            rows = r.json() if isinstance(r.json(), list) else r.json()["results"]
            self.assertEqual([x["body"] for x in rows], want)

    def test_links_count_each_review_once_outside_topics(self):
        """A review about taste and price is two topic mentions but one review for its rating band, outlet and platform."""
        from datetime import datetime, timezone
        from apps.masters.models import Industry, Platform
        from apps.outlets.models import Brand, BrandOutlet, Client
        from .api import _links
        from .models import Review
        brand = Brand.objects.create(client=Client.objects.create(name="C"), name="B", industry=Industry.objects.get(code="restaurant"))
        outlet = BrandOutlet.objects.create(brand=brand, outlet_name="O")
        for i, text in enumerate(["tasty food but overpriced", "very tasty", "lovely evening"]):
            Review.objects.create(outlet=outlet, platform=Platform.objects.get(pk="zomato"), external_review_id=str(i), body=text, rating=5,
                                  reviewed_at=datetime.now(timezone.utc))
        links = _links(Review.objects.all())
        self.assertEqual(sum(l["r"] for l in links if l["platform"] == "zomato"), 3)  # three reviews, not four rows
        self.assertEqual(sum(l["n"] for l in links if l["topic"] == "taste"), 2)
        self.assertEqual(sum(l["n"] for l in links), 4)

    def test_dine_in_reviews_are_marked(self):
        """A Zomato review saved with its full record and no order ID is a dine-in review; deliveries and old rows are not."""
        from datetime import datetime, timezone
        from apps.masters.models import Industry, Platform
        from apps.outlets.models import Brand, BrandOutlet, Client
        from .api import is_dine_in
        from .models import Review
        outlet = BrandOutlet.objects.create(brand=Brand.objects.create(client=Client.objects.create(name="C"), name="B", industry=Industry.objects.get(code="restaurant")), outlet_name="O")
        make = lambda i, raw, p="zomato": Review.objects.create(outlet=outlet, platform=Platform.objects.get(pk=p), external_review_id=str(i), body="x", rating=5,
                                                              reviewed_at=datetime.now(timezone.utc), raw=raw)
        self.assertTrue(is_dine_in(make(1, {"review_id": 1, "review_info": {"rating": 5}})))
        self.assertFalse(is_dine_in(make(2, {"review_id": 2, "review_info": {"rating": 5}, "order_id": 8864519341})))
        self.assertFalse(is_dine_in(make(3, None)))
        self.assertFalse(is_dine_in(make(4, {"review_info": {}}, "swiggy")))


class ModelTagTests(TestCase):
    """The local model's tags add to the keyword topics and decide praise or complaint; stale tags are ignored."""

    def test_tags_are_used_only_while_the_text_is_unchanged(self):
        import hashlib
        from datetime import datetime, timezone

        from apps.masters.models import Industry, Platform
        from apps.outlets.models import Brand, BrandOutlet, Client

        from .api import _by_topic
        from .models import Review

        outlet = BrandOutlet.objects.create(brand=Brand.objects.create(client=Client.objects.create(name="C"), name="B", industry=Industry.objects.get(code="restaurant")), outlet_name="O")
        tags = lambda text, t: {"h": hashlib.md5(text.encode()).hexdigest(), "m": "x", "t": t}
        make = lambda i, body, topic_tags: Review.objects.create(outlet=outlet, platform=Platform.objects.get(pk="zomato"), external_review_id=str(i), body=body, rating=4,
                                                                 reviewed_at=datetime.now(timezone.utc), topic_tags=topic_tags)
        a = make(1, "tasty but tiny", tags("tasty but tiny", {"taste": "positive", "quantity": "negative"}))
        b = make(2, "came cold", None)
        c = make(3, "edited: came cold", tags("the old words", {"price": "negative"}))
        d = make(4, "the delivery took long", tags("the delivery took long", {}))  # the model missed it, the words did not
        got = {t["slug"]: (t["count"], t["negative"]) for t in _by_topic(Review.objects.all())["topics"] if t["count"]}
        self.assertEqual(got, {"taste": (1, 0), "quantity": (1, 1), "cold": (2, 0), "service": (1, 0)})
        listed = lambda slug: {r.pk for r in topic_filter(Review.objects.all(), slug)}
        self.assertEqual((listed("quantity"), listed("cold"), listed("price"), listed("other")), ({a.pk}, {b.pk, c.pk}, set(), set()))
        self.assertEqual(listed("service"), {d.pk})
