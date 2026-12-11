from datetime import date

from django.core.management.base import BaseCommand

from apps.consult import service
from apps.outlets.models import Client


class Command(BaseCommand):
    help = "Build and send yesterday's consultation for each switched-on client. Run every half hour."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Say what would happen, change nothing")
        parser.add_argument("--day", help="Preview this day now (YYYY-MM-DD), whatever the time, sending nothing")
        parser.add_argument("--client", type=int, help="With --day: only this client id")
        parser.add_argument("--show", action="store_true", help="With --day: print each message")

    def handle(self, *args, **o):
        if o["day"]:
            day = date.fromisoformat(o["day"])
            clients = Client.objects.filter(id=o["client"]) if o["client"] else Client.objects.filter(is_active=True, is_demo=False)
            for client in clients:
                c = service.build(client, day, service.missing_data(client, day))
                if c is None:
                    self.stdout.write(f"{client.name}: no figures for that day, or already sent")
                    continue
                self.stdout.write(f"{client.name}: {len(c.findings)} findings")
                if o["show"]:
                    self.stdout.write(c.text + "\n\n---- email ----\n" + c.email_text + "\n")
            return
        for line in service.run(dry_run=o["dry_run"]):
            self.stdout.write(line)
