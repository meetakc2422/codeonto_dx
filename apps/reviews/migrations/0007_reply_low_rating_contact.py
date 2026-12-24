from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('reviews', '0006_review_topic_tags'),
    ]

    operations = [
        migrations.AddField(
            model_name='replyservice',
            name='low_rating_contact',
            field=models.CharField(blank=True, help_text="AI mode, Zomato: a line with the restaurant's number and/or email, added to the reply for a rating of 3 or below (a call to action), above the sign-off. Empty = none", max_length=400),
        ),
    ]
