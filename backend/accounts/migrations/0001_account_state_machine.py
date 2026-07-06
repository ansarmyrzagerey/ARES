# Generated migration for account state machine

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="UserAccountState",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("state", models.CharField(choices=[("active", "Active"), ("locked", "Locked"), ("challenged", "Challenged"), ("suspended", "Suspended")], db_index=True, default="active", max_length=20)),
                ("failed_attempts", models.PositiveIntegerField(default=0)),
                ("locked_until", models.DateTimeField(blank=True, null=True)),
                ("last_failed_attempt_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="account_state", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "User account state",
                "verbose_name_plural": "User account states",
                "db_table": "accounts_useraccountstate",
            },
        ),
        migrations.CreateModel(
            name="StateChangeLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_state", models.CharField(blank=True, choices=[("active", "Active"), ("locked", "Locked"), ("challenged", "Challenged"), ("suspended", "Suspended")], max_length=20)),
                ("to_state", models.CharField(choices=[("active", "Active"), ("locked", "Locked"), ("challenged", "Challenged"), ("suspended", "Suspended")], max_length=20)),
                ("reason", models.CharField(max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="state_changes", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "State change log",
                "verbose_name_plural": "State change logs",
                "db_table": "accounts_statechangelog",
                "ordering": ["-created_at"],
            },
        ),
    ]
