"""WhatsApp yesterday's sales report, and email yesterday's review report (from 10:00), to the clients each is switched on
for; also the dining slot alerts (slot_alerts.py). Run every half hour; it decides when to send.

    manage.py send_daily_reports --dry-run                                   # show who would get them, send nothing
    manage.py send_daily_reports --review-sample BRAND_ID --to a@b.com       # email a brand's review report for yesterday to one address now
    manage.py send_daily_reports --review-sample BRAND_ID --day 2026-12-10 --html sample.html   # write it to a file instead
    manage.py send_daily_reports --dining-sample "CLIENT NAME" --to a@b.com  # email a client's dining reviews for yesterday to one address now
"""

from django.core.management.base import BaseCommand, CommandError

from datetime import date, timedelta

from django.utils import timezone

from apps.alerts import daily_report, dining_reviews, review_report, slot_alerts
from apps.alerts.notify import IST
from apps.outlets.models import Brand, Client


class Command(BaseCommand):
    help = "WhatsApp yesterday's sales report to switched-on clients"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--review-sample", type=int, metavar="BRAND_ID", help="send or write one brand's review report now (not counted as the daily send)")
        parser.add_argument("--dining-sample", metavar="CLIENT", help="email one client's low dining reviews (Excel attached) to --to now (not counted as the daily send)")
        parser.add_argument("--day", help="with a sample: the day (default yesterday)")
        parser.add_argument("--to", help="with a sample: email it to this address")
        parser.add_argument("--html", help="with --review-sample: write the email's HTML to this file")

    def handle(self, *args, **opts):
        day = date.fromisoformat(opts["day"]) if opts["day"] else timezone.now().astimezone(IST).date() - timedelta(days=1)
        if opts["dining_sample"]:
            if not opts["to"]:
                raise CommandError("--dining-sample needs --to")
            found = list(Client.objects.filter(name__iexact=opts["dining_sample"].strip()))
            if len(found) != 1:
                raise CommandError(f"{len(found)} clients are named '{opts['dining_sample']}'")
            self.stdout.write(dining_reviews.send_sample(found[0], opts["to"], day))
            return
        if opts["review_sample"]:
            brand = Brand.objects.get(pk=opts["review_sample"])
            if opts["html"]:
                d = review_report.build(brand, day)
                if d is None:
                    self.stdout.write(f"{brand.name}: no reviews on {day}")
                    return
                subject, _text, html = review_report.render(d)
                open(opts["html"], "w").write(html)
                self.stdout.write(f"{subject}\nwritten to {opts['html']}")
            if opts["to"]:
                error, summary = review_report.send(brand, day, [opts["to"]])
                self.stdout.write(f"{brand.name}: {error or summary} -> {opts['to']}")
            return
        for line in daily_report.run(dry_run=opts["dry_run"]) + review_report.run(dry_run=opts["dry_run"]) + slot_alerts.run(dry_run=opts["dry_run"]) + dining_reviews.run(dry_run=opts["dry_run"]):
            self.stdout.write(line)
