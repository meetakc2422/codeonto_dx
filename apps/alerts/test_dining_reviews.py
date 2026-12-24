import io
from datetime import datetime, timedelta
from unittest.mock import patch

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from openpyxl import load_workbook

from apps.alerts import dining_reviews
from apps.alerts.models import AlertDelivery
from apps.alerts.notify import IST
from apps.masters.models import Industry, Platform
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.reviews.models import Review
from apps.stockouts.models import AlertRecipient

NOW = datetime(2026, 12, 23, 10, 0, tzinfo=IST)


class DiningReviewReportTests(TestCase):
    def setUp(self):
        self.client_ = Client.objects.create(name="Chelvies")
        brand = Brand.objects.create(client=self.client_, name="Chelvies Coffee", industry=Industry.objects.first())
        self.cp = BrandOutlet.objects.create(brand=brand, area="CP")
        self.noida = BrandOutlet.objects.create(brand=brand, area="Noida")
        self.n = 0

    def review(self, outlet=None, rating=2, at=NOW - timedelta(days=1), body="Stale <b>avocado</b>", order_id=None, **kw):
        self.n += 1
        return Review.objects.create(outlet=outlet or self.cp, platform=Platform.objects.get(code="zomato"), external_review_id=str(self.n), author_name="Asha",
                                     rating=rating, body=body, reviewed_at=at, raw={"review_info": {"rating": rating}, "order_id": order_id}, **kw)

    def person(self, address="ops@example.com", channel="email", on=True, outlets=()):
        r = AlertRecipient.objects.create(client=self.client_, channel=channel, address=address, dining_review_report=on)
        r.outlets.set(outlets)
        return r

    def test_only_yesterdays_dine_in_reviews_of_three_stars_or_below(self):
        self.person()
        self.review(rating=3, body="three")
        self.review(rating=1, body="one")
        self.review(rating=4, body="four")
        self.review(body="delivery", order_id="77")
        self.review(body="today", at=NOW.replace(hour=0, minute=1))
        self.review(body="day before", at=NOW.replace(day=21, hour=23, minute=59))
        dining_reviews.run(NOW)
        body = mail.outbox[0].body
        self.assertEqual(mail.outbox[0].subject, "2 dining reviews of 3 stars or below · Chelvies Coffee · Tue 22 Dec")
        self.assertTrue("three" in body and "one" in body)
        for other in ("four", "delivery", "today", "day before"):
            self.assertNotIn(other, body)

    def test_sent_once_and_only_to_those_who_ticked_it(self):
        self.person()
        self.person("other@example.com", on=False)
        self.review()
        dining_reviews.run(NOW)
        dining_reviews.run(NOW + timedelta(minutes=30))
        self.assertEqual([m.to for m in mail.outbox], [["ops@example.com"]])
        self.assertTrue(mail.outbox[0].body.startswith("Greetings from SocialSpork,"))
        self.assertIn("<body>\n<p>Greetings from SocialSpork,</p>", mail.outbox[0].alternatives[0][0])
        self.assertIn("2★ Asha: Stale <b>avocado</b> (No reply yet)", mail.outbox[0].body)
        self.assertIn('<td valign="top">Stale &lt;b&gt;avocado&lt;/b&gt;</td>', mail.outbox[0].alternatives[0][0])

    def test_the_excel_holds_every_review_as_words(self):
        self.person()
        self.review(rating=1, body="=1+1 bad\x0b food")
        self.review(outlet=self.noida, rating=3)
        dining_reviews.run(NOW)
        name, data, _ = mail.outbox[0].attachments[0]
        self.assertEqual(name, "Chelvies Coffee dining reviews 22 Dec 2026.xlsx")
        ws = load_workbook(io.BytesIO(data)).active
        rows = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
        self.assertEqual(rows[0], [datetime(2026, 12, 22, 10, 0), "Chelvies Coffee", "CP", 1, "Asha", "=1+1 bad food", "No reply yet", None])
        self.assertEqual((len(rows), rows[1][2], ws["F2"].data_type), (2, "Noida", "s"))

    def test_a_sample_goes_to_one_address_and_is_not_counted(self):
        self.review()
        out = io.StringIO()
        call_command("send_daily_reports", dining_sample="chelvies", to="me@example.com", day="2026-12-22", stdout=out)
        self.assertIn("sample sent, 1 dining review", out.getvalue())
        self.assertEqual([m.to for m in mail.outbox], [["me@example.com"]])
        self.assertEqual(AlertDelivery.objects.count(), 0)

    def test_each_person_gets_only_their_outlets(self):
        self.person("cp@example.com", outlets=[self.cp])
        self.person("noida@example.com", outlets=[self.noida])
        self.review(outlet=self.cp)
        dining_reviews.run(NOW)
        self.assertEqual([m.to for m in mail.outbox], [["cp@example.com"]])

    def test_nothing_low_or_before_eight_sends_nothing(self):
        self.person()
        self.review(rating=5)
        self.assertEqual(dining_reviews.run(NOW), [])
        self.review()
        self.assertEqual(dining_reviews.run(NOW.replace(hour=7, minute=30)), [])
        self.assertEqual(len(dining_reviews.run(NOW.replace(hour=8), dry_run=True)), 1)
        self.assertEqual((len(mail.outbox), AlertDelivery.objects.count()), (0, 0))

    def test_whatsapp_fits_the_template_and_counts_the_rest(self):
        self.person("919876543210", "whatsapp")
        for _ in range(12):
            self.review(body="word " * 60)
        with patch.object(dining_reviews, "_whatsapp", return_value=None) as send:
            dining_reviews.run(NOW)
        params = send.call_args.args[2]
        self.assertEqual(params[0], "12 dining reviews of 3 stars or below")
        self.assertLess(len(params[4]), 450)
        shown = params[4].count("★ by Asha,")
        self.assertIn(f"+{12 - shown} more", params[4])

    def test_whatsapp_bullets_name_the_customer(self):
        self.review(rating=3, body="Bad toast\nCold | coffee")
        self.review(outlet=self.noida, rating=1, body="")
        text = dining_reviews.whatsapp_text(dining_reviews.low_reviews([self.cp.id, self.noida.id], NOW.date() - timedelta(days=1)))
        self.assertEqual(text, '• Noida: 1★ by Asha, "No comment, rating only" • CP: 3★ by Asha, "Bad toast Cold | coffee"')

    def test_the_setting_can_be_saved_from_the_page(self):
        from apps.alerts.recipients_api import TOGGLES
        self.assertIn("dining_review_report", TOGGLES)
