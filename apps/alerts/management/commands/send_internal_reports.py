"""WhatsApp the team's internal reports (Reports control page) when they are due, and what each menu check found (menu_report.py). Last, reads a few outlets' EazyDiner offers (metrics/eazydiner.py). Run every 5 minutes; it decides when to send.

    manage.py send_internal_reports --dry-run     # show what would go out and the message, send nothing
"""

import logging

from django.core.management.base import BaseCommand

from apps.alerts import internal_reports, menu_report, slot_report
from apps.metrics import eazydiner
from apps.alerts.notify import IST
from django.utils import timezone

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Send the internal WhatsApp reports that are due"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        for job in (internal_reports, slot_report, menu_report, eazydiner):
            try:
                for line in job.run(dry_run=opts["dry_run"]):
                    self.stdout.write(line)
            except Exception:  # one report's trouble must not stop the others
                log.exception("%s failed", job.__name__)
                self.stderr.write(f"{job.__name__} failed, see the log")
        if opts["dry_run"]:
            self.stdout.write("\n" + internal_reports.compose(timezone.now().astimezone(IST).date())["preview"])
