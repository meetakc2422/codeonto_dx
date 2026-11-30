"""One-off: fill each stored Zomato order's commissionable_gst for payouts collected before the column was read.

Zomato's sheet builds the commissionable value as (subtotal after restaurant discounts) + (packaging) + (customer GST part).
From the orders already stored the GST part is what is left of the commissionable value after the first two. Run once after
the migration; payouts collected from now on carry the sheet's own figure. Use --dry-run to see the total without saving."""

from django.core.management.base import BaseCommand

from apps.payouts.models import PayoutOrder


class Command(BaseCommand):
    help = "Derive commissionable_gst for stored Zomato orders from their other columns"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, dry_run=False, **opts):
        rows = PayoutOrder.objects.filter(cycle__platform_id="zomato", commissionable_value__gt=0, commissionable_gst=0)
        found, total, batch = 0, 0, []
        for o in rows.only("id", "subtotal", "restaurant_discount", "packaging_charge", "commissionable_value", "gst_collected").iterator(chunk_size=2000):
            gst = o.commissionable_value - (o.subtotal - o.restaurant_discount) - o.packaging_charge
            # only a real GST part: positive, about the size of the GST collected (cents of rounding are not GST)
            if gst >= 1 and gst <= o.gst_collected + 1:
                o.commissionable_gst, found, total = gst, found + 1, total + gst
                batch.append(o)
        if not dry_run:
            PayoutOrder.objects.bulk_update(batch, ["commissionable_gst"], batch_size=1000)
        self.stdout.write(f"{'Would fill' if dry_run else 'Filled'} {found} orders, GST charged a fee on: {total:.2f}")
