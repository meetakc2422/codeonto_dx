from django.db import migrations

from apps.assistant.views_sql import SCOPE_SQL


class Migration(migrations.Migration):
    """The scope of our own staff can now leave clients out ("*-12"): the demo client's made-up figures never reach an answer."""

    dependencies = [
        ("assistant", "0004_payout_views"),
        ("outlets", "0009_client_is_demo"),
    ]
    operations = [
        migrations.RunSQL(SCOPE_SQL, reverse_sql=migrations.RunSQL.noop),
    ]
