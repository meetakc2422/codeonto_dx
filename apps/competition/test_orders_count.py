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


class OverallRatingTests(SimpleTestCase):
    """The rating in a restaurant page's header: the overall one, not the 'For you' one."""

    def toggle(self, on, off, off_label="14K+ orders"):
        return [{"rating_container": {"rating": {"toggle_rating": {
            "on_state_data": {"title": {"text": on}, "bottom_button": {"text": "For you"}},
            "off_state_data": {"title": {"text": off}, "bottom_button": {"text": off_label}}}}}}]

    def test_the_overall_rating_is_read_not_the_one_for_you(self):
        from .zomato import _overall_rating
        self.assertEqual(_overall_rating(self.toggle("4.6", "4.7")), (4.7, ""))

    def test_a_toggle_that_only_holds_the_for_you_rating_is_not_taken(self):
        from .zomato import _overall_rating
        self.assertEqual(_overall_rating(self.toggle("4.6", "4.7", off_label="For you")), (None, ""))

    def test_the_older_overall_rating_label_still_works(self):
        from .zomato import _overall_rating
        self.assertEqual(_overall_rating([{"title": {"text": "Overall rating (2.9K+)"}}, {"x": {"text": "4.1"}}]), (4.1, "2.9K+"))

    def test_no_rating_in_the_header_gives_none(self):
        from .zomato import _overall_rating
        self.assertEqual(_overall_rating([{"title": {"text": "KFC"}}]), (None, ""))
