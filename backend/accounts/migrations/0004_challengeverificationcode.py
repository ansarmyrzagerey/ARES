# Challenge verification code storage for mocked email verification

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("accounts", "0003_riskassessmentlog_llm_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="ChallengeVerificationCode",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=10)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("used_at", models.DateTimeField(blank=True, null=True)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="challenge_codes", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "verbose_name": "Challenge verification code",
                "verbose_name_plural": "Challenge verification codes",
                "db_table": "accounts_challengeverificationcode",
                "ordering": ["-created_at"],
            },
        ),
    ]
