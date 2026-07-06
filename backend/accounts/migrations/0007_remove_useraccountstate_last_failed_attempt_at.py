from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_userprofile"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="useraccountstate",
            name="last_failed_attempt_at",
        ),
    ]

