from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.consult import templates
from apps.consult.service import TOP


class Command(BaseCommand):
    help = "Show the daily consultation's WhatsApp templates in Meta; --apply submits the missing ones for approval."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Submit the missing templates to Meta")
        parser.add_argument("--show", action="store_true", help="Print each template's text")

    def handle(self, *args, **o):
        waba, token = settings.WHATSAPP_BUSINESS_ACCOUNT_ID, settings.WHATSAPP_BEARER_TOKEN
        if not (waba and token):
            raise CommandError("Set WHATSAPP_BUSINESS_ACCOUNT_ID and WHATSAPP_BEARER_TOKEN in .env")
        have = templates.existing(waba, token)
        for count in range(TOP + 1):
            name = templates.name(count)
            if o["show"]:
                self.stdout.write(f"---- {name} ----\n{templates.body(count)}\n[ {templates.BUTTON} ]\n")
            if name in have:
                self.stdout.write(f"{name}: already exists, {have[name]}")
            elif o["apply"]:
                self.stdout.write(f"{name}: {templates.submit(waba, token, count)}")
            else:
                self.stdout.write(f"{name}: missing (run with --apply to submit)")
