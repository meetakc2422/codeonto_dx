from datetime import datetime, timedelta

from django.core import mail
from django.test import TestCase

from apps.alerts import slot_alerts
from apps.alerts.notify import IST
from apps.masters.models import Industry
from apps.metrics.models import DiningOfferSnapshot, DiningSlotAlert
from apps.outlets.models import Brand, BrandOutlet, Client, ZomatoOutlet
from apps.stockouts.models import AlertRecipient


class SlotAlertTests(TestCase):
    def setUp(self):
        client = Client.objects.create(name="Mimi")
        brand = Brand.objects.create(client=client, name="Mimi's Pizza", industry=Industry.objects.first())
        z = ZomatoOutlet.objects.create(res_id="900", is_dining=True)
        self.outlet = BrandOutlet.objects.create(brand=brand, area="Phase 7", zomato=z)
        DiningSlotAlert.objects.create(outlet=self.outlet, lunch_below=10)
        AlertRecipient.objects.create(client=client, channel="email", address="ops@example.com", dining_alerts=True)
        AlertRecipient.objects.create(client=client, channel="email", address="other@example.com")
        self.now = datetime(2026, 12, 17, 12, 0, tzinfo=IST)

    def reading(self, left, meal="Lunch", ago=5):
        DiningOfferSnapshot.objects.create(res_id="900", outlet=self.outlet, taken_at=self.now - timedelta(minutes=ago),
                                           for_date=self.now.date(), meal_time=meal, offer="FLAT 20% OFF", slots_left=left)

    def test_low_slots_are_sent_once_to_those_who_asked(self):
        self.reading(4)
        slot_alerts.run(self.now)
        slot_alerts.run(self.now + timedelta(minutes=30))
        self.assertEqual([m.to for m in mail.outbox], [["ops@example.com"]])
        self.assertIn("Lunch FLAT 20% OFF, 4 left", mail.outbox[0].body)
        self.assertEqual(mail.outbox[0].subject, "4 lunch slots left today · Mimi's Pizza, Phase 7")
        html = mail.outbox[0].alternatives[0][0]
        for part in ("Flat 20% off", "below 10", "/assets/logo-mark.png", "/assets/email-watermark.png", "/#/dining"):
            self.assertIn(part, html)

    def test_nothing_at_the_limit_out_of_hours_or_for_another_meal(self):
        self.reading(10)
        self.reading(2, meal="Dinner")
        self.assertEqual(slot_alerts.run(self.now), [])
        self.assertEqual(slot_alerts.run(self.now.replace(hour=15)), [])
        self.assertEqual(len(mail.outbox), 0)

    def test_an_old_reading_is_not_used(self):
        self.reading(4, ago=120)
        self.assertIn("skipped", slot_alerts.run(self.now)[0])
        self.assertEqual(len(mail.outbox), 0)
