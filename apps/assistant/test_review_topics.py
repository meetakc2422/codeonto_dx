import json
from datetime import datetime, timezone

from django.test import TestCase, override_settings

from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.reviews.models import Review

from . import graph
from .review_topics import top_topics


def review(outlet, n, body, rating, day=5):
    Review.objects.create(outlet=outlet, platform_id="zomato", external_review_id=str(n), body=body, rating=rating,
                          reviewed_at=datetime(2026, 10, day, 12, tzinfo=timezone.utc))


class TopTopicsTests(TestCase):
    def setUp(self):
        self.mine, self.other = Client.objects.create(name="Mine"), Client.objects.create(name="Other")
        industry = Industry.objects.first()
        brand = Brand.objects.create(client=self.mine, name="Burgers", industry=industry)
        self.baner = BrandOutlet.objects.create(brand=brand, outlet_name="Baner")
        self.kothrud = BrandOutlet.objects.create(brand=brand, outlet_name="Kothrud")
        theirs = BrandOutlet.objects.create(brand=Brand.objects.create(client=self.other, name="Pizza", industry=industry), outlet_name="Baner")
        review(self.baner, 1, "Food was cold", 1)
        review(self.baner, 2, "Cold and late", 2)
        review(self.kothrud, 3, "Not cold at all, loved it", 5)
        review(self.kothrud, 4, "", 4)
        review(theirs, 5, "Found a hair", 1)

    def counts(self, res):
        return {t["topic"]: (t["mentions"], t["complaints"]) for t in res["topics"]}

    def test_counts_every_matching_review_of_this_client_only(self):
        res = top_topics(self.mine.id)
        self.assertEqual((res["reviews"], res["with_text"]), (4, 3))
        self.assertEqual(res["topics"][0]["topic"], "Cold food")
        self.assertEqual(self.counts(res)["Cold food"], (2, 2))
        self.assertNotIn("Food safety", self.counts(res))

    def test_outlet_limit_and_filters(self):
        self.assertEqual(top_topics(self.mine.id, [self.kothrud.id])["reviews"], 2)
        self.assertEqual(top_topics(self.mine.id, [])["reviews"], 0)
        self.assertEqual(top_topics(self.mine.id, outlet="baner")["reviews"], 2)
        self.assertEqual(top_topics(self.mine.id, start="2026-10-06")["reviews"], 0)

    def test_the_tool_keeps_the_scope_and_reports_a_bad_date(self):
        trace = []
        tool = graph._topics_tool(self.mine.id, trace)
        self.assertEqual(json.loads(tool.invoke({"outlet": "Baner"}))["reviews"], 2)
        self.assertIn("Bad filter", tool.invoke({"start": "last week"}))

    def test_offered_only_when_switched_on(self):
        with override_settings(ASSISTANT_REVIEW_TOOLS=False):
            self.assertEqual([t.name for t in graph._tools(self.mine.id, [])], ["describe_schema", "run_sql"])
        with override_settings(ASSISTANT_REVIEW_TOOLS=True):
            self.assertEqual([t.name for t in graph._tools(self.mine.id, [])], ["describe_schema", "run_sql", "top_topics"])
