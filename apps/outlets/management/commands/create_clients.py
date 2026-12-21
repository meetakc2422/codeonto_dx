"""Create new clients and their brands (restaurants), so map_from_sheet can then fill their ids.

    python manage.py create_clients --groups clients.txt           # report only
    python manage.py create_clients --groups clients.txt --apply
    python manage.py create_clients --from-sheet SHEET_URL_OR_CSV  # report: one client per brand the app does not know yet
    python manage.py create_clients --from-sheet SHEET_URL_OR_CSV --apply

clients.txt: one client per line, its brands after a colon, separated by semicolons:
    Neelkanth: Neelkanth Sweets; Neelkanth Green Veg Restaurant; Melt Bakery By Neelkanth
    Moti Mahal: Moti Mahal Delux; Moti Mahal Restaurant & Bar
Existing clients and brands are reused by name, never duplicated. Brands are created in the restaurant industry."""
from django.core.management.base import BaseCommand, CommandError

from apps.masters.models import Industry
from apps.outlets.management.commands.map_from_sheet import key, sheet_rows
from apps.outlets.models import Brand, Client


def parse_groups(text: str) -> list[tuple[str, list[str]]]:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        client, _, brands = line.partition(":")
        names = [b.strip() for b in brands.split(";") if b.strip()] or [client.strip()]
        out.append((client.strip(), names))
    return out


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--groups")
        parser.add_argument("--from-sheet")
        parser.add_argument("--apply", action="store_true")

    def handle(self, groups=None, from_sheet=None, apply=False, **opts):
        if bool(groups) == bool(from_sheet):
            raise CommandError("Give exactly one of --groups FILE or --from-sheet SOURCE.")
        if groups:
            wanted = parse_groups(open(groups, encoding="utf-8").read())
        else:
            names = list(dict.fromkeys(r["brand"] for r in sheet_rows(from_sheet)))
            wanted = [(n, [n]) for n in names]
        industry = Industry.objects.filter(code="restaurant").first()
        if apply and not industry:
            raise CommandError("No 'restaurant' industry found.")
        new_clients = new_brands = 0
        for client_name, brands in wanted:
            client = next((c for c in Client.objects.all() if key(c.name) == key(client_name)), None)
            todo = []
            for name in brands:
                other = next((b for b in Brand.objects.select_related("client") if key(b.name) == key(name)), None)
                if other and client and other.client_id == client.pk:
                    continue
                if other:
                    self.stdout.write(f"  SKIPPED brand {name}: already exists under client {other.client}")
                    continue
                todo.append(name)
            if not todo:
                continue  # nothing to add, so no empty client is made
            if not client:
                self.stdout.write(f"new client  {client_name}")
                new_clients += 1
                if apply:
                    client = Client.objects.create(name=client_name)
            for name in todo:
                self.stdout.write(f"  new brand {name}")
                new_brands += 1
                if apply:
                    Brand.objects.create(client=client, name=name, industry=industry)
        self.stdout.write(f"{'Created' if apply else 'Would create'} {new_clients} clients and {new_brands} brands." + ("" if apply else " Nothing changed; add --apply."))
