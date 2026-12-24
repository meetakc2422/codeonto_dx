"""Zomato's "Sales" (kpi gross_revenue) turned out to be after the restaurant's discounts, not before them (checked against its
order totals, 2026-12-22): the figure is named for what it is, Zomato's own Sales."""

from django.db import migrations


def rename(apps, schema_editor):
    apps.get_model("masters", "Kpi").objects.filter(code="gross_revenue", name="Gross Revenue").update(name="Zomato Sales (after discounts)")


def back(apps, schema_editor):
    apps.get_model("masters", "Kpi").objects.filter(code="gross_revenue", name="Zomato Sales (after discounts)").update(name="Gross Revenue")


class Migration(migrations.Migration):
    dependencies = [("masters", "0008_discount_of_sales_kpi")]
    operations = [migrations.RunPython(rename, back)]
