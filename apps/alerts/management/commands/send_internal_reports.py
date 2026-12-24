"""WhatsApp the team's internal reports (Reports control page) when they are due. Run every 5 minutes; it decides when to send.

    manage.py send_internal_reports --dry-run     # show what would go out and the message, send nothing
"""

from django.core.management.base import BaseCommand

from apps.alerts import internal_reports
from apps.alerts.notify import IST
from django.utils import timezone


class Command(BaseCommand):
    help = "Send the internal WhatsApp reports that are due"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        for line in internal_reports.run(dry_run=opts["dry_run"]):
            self.stdout.write(line)
        if opts["dry_run"]:
            self.stdout.write("\n" + internal_reports.compose(timezone.now().astimezone(IST).date())["preview"])
