from django.db import migrations, models


class Migration(migrations.Migration):
    """Each number gets its own brands. Numbers already on the list were getting every brand, so they keep that; new ones must be given theirs."""

    dependencies = [
        ("alerts", "0006_rejectedorder"),
        ("outlets", "0019_client_stockout_tracking"),
    ]

    operations = [
        migrations.AddField(
            model_name="internalreportrecipient",
            name="all_brands",
            field=models.BooleanField(default=True, help_text="Gets every brand we manage; otherwise only the brands picked, and nothing when none is"),
        ),
        migrations.AlterField(
            model_name="internalreportrecipient",
            name="all_brands",
            field=models.BooleanField(default=False, help_text="Gets every brand we manage; otherwise only the brands picked, and nothing when none is"),
        ),
        migrations.AddField(
            model_name="internalreportrecipient",
            name="brands",
            field=models.ManyToManyField(blank=True, db_table="internal_report_recipient_brands", related_name="+", to="outlets.brand"),
        ),
    ]
