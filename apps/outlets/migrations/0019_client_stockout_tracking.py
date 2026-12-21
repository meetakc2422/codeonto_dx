from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('outlets', '0018_client_report_emails'),
    ]

    operations = [
        # clients that exist today keep being tracked; new clients start switched off
        migrations.AddField(
            model_name='client',
            name='stockout_tracking',
            field=models.BooleanField(default=True, help_text="Read this client's live menus every few minutes to record items going out of stock. Off = no requests are made for them", verbose_name='Stock-out tracking'),
        ),
        migrations.AlterField(
            model_name='client',
            name='stockout_tracking',
            field=models.BooleanField(db_default=False, default=False, help_text="Read this client's live menus every few minutes to record items going out of stock. Off = no requests are made for them", verbose_name='Stock-out tracking'),
        ),
    ]
