"""The "43K+ orders in 12 months" line on a Zomato restaurant page."""

from django.test import SimpleTestCase

from .zomato import orders_12m


class OrdersCountTests(SimpleTestCase):
    def test_it_is_read_wherever_it_sits_in_the_header(self):
        page = [{}, {"card": {"items": [{"title": {"text": "43K+ orders in 12 months"}}], "button": {"text": "43K+ orders"}}}]
        self.assertEqual(orders_12m(page), "43K+")

    def test_nothing_when_zomato_shows_no_count(self):
        self.assertEqual(orders_12m([{"title": {"text": "We accept orders above ₹50"}}]), "")
        self.assertEqual(orders_12m(None), "")
