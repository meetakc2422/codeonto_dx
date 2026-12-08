"""WhatsApp yesterday's sales report to the clients it is switched on for. Run every half hour; it decides when to send.

    manage.py send_daily_reports --dry-run    # show who would get it, send nothing
"""

from django.core.management.base import BaseCommand

from apps.alerts import daily_report


class Command(BaseCommand):
    help = "WhatsApp yesterday's sales report to switched-on clients"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        for line in daily_report.run(dry_run=opts["dry_run"]):
            self.stdout.write(line)
