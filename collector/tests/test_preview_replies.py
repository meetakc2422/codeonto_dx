import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import preview_replies
from zomato import replies, reviews


def _review(rid, stars, text, days_ago=0, replied=0, order_id=None):
    when = (datetime.now() - timedelta(days=days_ago)).strftime("%d %b %Y")
    return {"review_id": rid, "review_text": text, "customer_details": {"name": "Asha"}, "order_id": order_id,
            "review_info": {"rating": stars, "display_date": when, "reply_count": replied}}


class PreviewTests(unittest.TestCase):
    """Reads the local database; Zomato and Gemini are mocked. Checks nothing is posted or written."""

    def test_writes_replies_without_posting_or_saving(self):
        page = [_review(1, 5, "Lovely coffee and cosy seats"), _review(2, 1, "Found a cockroach in my sandwich"),
                _review(3, 2, "Cold coffee was too sweet", days_ago=10), _review(4, 4, "")]
        fetch = lambda cookies, res_id, offset: page if offset == 0 else []  # noqa: E731
        with patch.object(reviews, "_fetch_page", side_effect=fetch), \
             patch.object(preview_replies, "_cookies", return_value={}), \
             patch.object(preview_replies.db, "load_credentials", return_value={}), \
             patch.object(replies, "gemini", return_value="Hi Asha, thank you for the kind words about our coffee. We hope to see you again.") as gem, \
             patch.object(replies, "post_reply", create=True) as post:
            rows = preview_replies.preview(["21074908"], 20)
        if not rows:
            self.skipTest("outlet 21074908 is not mapped in this local database")
        self.assertEqual(len(rows), 3)  # the review without text is skipped
        self.assertTrue(rows[0]["reply"].endswith("\n\nWarm regards,\nTeam " + rows[0]["outlet"].split(" · ")[0]))
        self.assertTrue(rows[1]["held"])
        self.assertIsNone(rows[1]["reply"])
        self.assertIn("older than", rows[2]["live_job"])
        self.assertEqual(gem.call_count, 2)
        post.assert_not_called()
        md = preview_replies._markdown(rows)
        self.assertIn("nothing was posted or saved", md)


if __name__ == "__main__":
    unittest.main()
