# Generated migration for risk scoring and IP tracking

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("accounts", "0001_account_state_machine"),
    ]

    operations = [
        migrations.CreateModel(
            name="UserKnownIP",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ip_address", models.GenericIPAddressField()),
                ("first_seen", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="known_ips", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "User known IP",
                "verbose_name_plural": "User known IPs",
                "db_table": "accounts_userknownip",
            },
        ),
        migrations.CreateModel(
            name="RiskAssessmentLog",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("score", models.PositiveIntegerField()),
                ("factors_json", models.JSONField(default=dict)),
                ("decision", models.CharField(max_length=20)),
                ("reason", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="risk_assessments", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "Risk assessment log",
                "verbose_name_plural": "Risk assessment logs",
                "db_table": "accounts_riskassessmentlog",
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="userknownip",
            constraint=models.UniqueConstraint(fields=("user", "ip_address"), name="accounts_userknownip_user_ip_unique"),
        ),
    ]
