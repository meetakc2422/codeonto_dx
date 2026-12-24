"""Gross Sales (before discounts) for the Sales tab: each app's sales plus its discount given. Worked out when read (apps.metrics.api),
never stored. Zomato's own Sales (gross_revenue) is already after discounts, so the tab shows this and Net Revenue instead of it."""

from django.db import migrations


def load(apps, schema_editor):
    Kpi = apps.get_model("masters", "Kpi")
    old = Kpi.objects.filter(code="gross_revenue").first()
    if not old:
        return
    Kpi.objects.get_or_create(code="gross_sales", defaults=dict(
        name="Gross Sales (before discounts)", module=old.module, unit="currency", aggregation="sum",
        higher_is_better=True, sort_order=old.sort_order))


def unload(apps, schema_editor):
    apps.get_model("masters", "Kpi").objects.filter(code="gross_sales").delete()


class Migration(migrations.Migration):
    dependencies = [("masters", "0009_zomato_sales_name")]
    operations = [migrations.RunPython(load, unload)]
