"""Two discount percentages: Zomato's own figure covers only discounted orders, so it is renamed, and a share of all
sales is added (worked out when read, see apps.metrics.api)."""

from django.db import migrations


def load(apps, schema_editor):
    Kpi = apps.get_model("masters", "Kpi")
    old = Kpi.objects.filter(code="discount_pct_revenue").first()
    if not old:
        return
    Kpi.objects.get_or_create(code="discount_pct_sales", defaults=dict(
        name="Discount % of Revenue", module=old.module, unit="percent", aggregation="weighted_avg",
        higher_is_better=False, sort_order=old.sort_order))
    old.name = "Discount % on Discounted Orders"
    old.sort_order += 1
    old.save(update_fields=["name", "sort_order"])


class Migration(migrations.Migration):
    dependencies = [("masters", "0007_rename_uptime_stockout_modules")]
    operations = [migrations.RunPython(load, migrations.RunPython.noop)]
