import tempfile
from datetime import datetime, timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings

from apps.alerts import daily_report
from apps.alerts.models import AlertDelivery
from apps.masters.models import Industry, Kpi
from apps.metrics.models import MetricDaily
from apps.outlets.models import Brand, BrandOutlet, Client


@override_settings(SHARED_REPORTS_DIR=tempfile.mkdtemp())
class DailyReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.client_row = Client.objects.create(name="C", contact_phone="9999999999", daily_report=True)
        brand = Brand.objects.create(client=cls.client_row, name="B", industry=Industry.objects.first())
        cls.outlet = BrandOutlet.objects.create(brand=brand, outlet_name="Alpha", city="Delhi")
        cls.brand = brand

    def setUp(self):
        self.now = datetime.now(daily_report.IST).replace(hour=11, minute=0)
        self.day = self.now.date() - timedelta(days=1)
        for platform in ("zomato", "swiggy"):
            self.add(platform, self.day - timedelta(days=1))

    def add(self, platform, day):
        MetricDaily.objects.create(outlet=self.outlet, platform_id=platform, kpi=Kpi.objects.get(code="delivered_orders"), metric_date=day, value=5)

    def run_it(self, hour=11):
        return daily_report.run(now=self.now.replace(hour=hour))

    @patch.object(daily_report, "_whatsapp", return_value=None)
    def test_waits_for_both_apps_then_sends_once(self, wa):
        self.add("zomato", self.day)
        self.assertIn("Swiggy", self.run_it()[0])
        wa.assert_not_called()
        self.add("swiggy", self.day)
        self.run_it()
        self.run_it()
        wa.assert_called_once()
        phone, template, params = wa.call_args.args
        self.assertEqual((phone, template, params[0]), ("9999999999", "daily_sales_report", "B"))
        self.assertIn("/r/", params[2])

    @patch.object(daily_report, "_whatsapp", return_value=None)
    def test_switched_off_or_out_of_hours_sends_nothing(self, wa):
        self.add("zomato", self.day)
        self.add("swiggy", self.day)
        self.assertEqual(self.run_it(hour=6), [])
        Client.objects.filter(pk=self.client_row.pk).update(daily_report=False)
        self.assertEqual(self.run_it(), [])
        wa.assert_not_called()

    @patch.object(daily_report, "_whatsapp", return_value="HTTP 400")
    def test_failures_are_retried_three_times(self, wa):
        self.add("zomato", self.day)
        self.add("swiggy", self.day)
        for _ in range(5):
            self.run_it()
        self.assertEqual(wa.call_count, 3)

    @override_settings(ALERT_OPS_EMAILS="ops@example.com")
    def test_team_is_told_once_when_late(self):
        self.run_it(hour=16)
        self.run_it(hour=17)
        self.assertEqual(AlertDelivery.objects.filter(status="late").count(), 1)
