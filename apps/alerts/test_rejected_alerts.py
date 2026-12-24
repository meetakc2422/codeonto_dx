"""Rejected / timed-out order alerts: who gets them, once only, and no backlog for someone who just switched them on."""

from datetime import timedelta

from django.core import mail
from django.test import TestCase
from django.utils import timezone

from apps.alerts import notify
from apps.alerts.models import AlertDelivery, RejectedOrder
from apps.masters.models import Industry
from apps.outlets.models import Brand, BrandOutlet, Client
from apps.stockouts.models import AlertRecipient


class RejectedAlertTests(TestCase):
    def setUp(self):
        client = Client.objects.create(name="Lulu")
        brand = Brand.objects.create(client=client, name="Lulu's Pizza", industry=Industry.objects.first())
        self.a = BrandOutlet.objects.create(brand=brand, area="Phase 7")
        self.b = BrandOutlet.objects.create(brand=brand, area="Phase 3")
        self.client_ = client
        self.asked = AlertRecipient.objects.create(client=client, channel="email", address="ops@example.com", rejection_alerts=True)
        self.not_asked = AlertRecipient.objects.create(client=client, channel="email", address="other@example.com")
        self.now = timezone.now()

    def order(self, oid, outlet=None, state="rejected", ago=10, **kw):
        return RejectedOrder.objects.create(outlet=outlet or self.a, platform="zomato", order_id=oid, state=state, placed_at=self.now - timedelta(minutes=ago),
                                            items=kw.get("items", "2 x Aloo Paratha"), amount=kw.get("amount", 420), reason=kw.get("reason", "Rejected by customer"))

    def test_off_by_default_and_sent_once_to_those_who_ticked_it(self):
        self.assertFalse(self.not_asked.rejection_alerts)
        self.order("1")
        notify.run()
        notify.run()
        self.assertEqual([m.to for m in mail.outbox], [["ops@example.com"]])
        self.assertIn("Rejected or timed-out order", mail.outbox[0].subject)
        self.assertIn("Lulu's Pizza · Phase 7 · Zomato order rejected", mail.outbox[0].body)
        self.assertIn("2 x Aloo Paratha, ₹420 (Rejected by customer)", mail.outbox[0].body)

    def test_a_timed_out_order_says_so(self):
        self.order("2", state="timeout", reason="Not accepted in time")
        notify.run()
        self.assertIn("order timed out (not answered in time)", mail.outbox[0].body)

    def test_only_the_recipients_outlets(self):
        self.asked.outlets.add(self.b)
        self.order("3", outlet=self.a)
        notify.run()
        self.assertEqual(len(mail.outbox), 0)
        self.order("4", outlet=self.b)
        notify.run()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Phase 3", mail.outbox[0].body)

    def test_old_orders_are_not_alerted(self):
        self.order("5", ago=60 * 24)
        notify.run()
        self.assertEqual(len(mail.outbox), 0)

    def test_switching_it_on_later_starts_from_now(self):
        self.order("6")
        self.not_asked.rejection_alerts = True
        self.not_asked.save()
        notify.run(bootstrap=True, only=self.not_asked)  # what the settings page does when a recipient is saved
        self.assertEqual(AlertDelivery.objects.filter(recipient=self.not_asked, status="skipped").count(), 1)
        notify.run()
        self.assertEqual([m.to for m in mail.outbox], [["ops@example.com"]])
        self.order("7")
        notify.run()
        self.assertEqual(sorted(m.to[0] for m in mail.outbox[1:]), ["ops@example.com", "other@example.com"])

    def test_the_setting_is_offered_on_the_alerts_page(self):
        from apps.alerts.recipients_api import TOGGLES

        self.assertIn("rejection_alerts", TOGGLES)
