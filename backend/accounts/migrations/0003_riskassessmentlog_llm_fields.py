# Add LLM request/response logging fields to RiskAssessmentLog

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_risk_and_known_ips"),
    ]

    operations = [
        migrations.AddField(
            model_name="riskassessmentlog",
            name="llm_used",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="riskassessmentlog",
            name="llm_request_json",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="riskassessmentlog",
            name="llm_response_json",
            field=models.JSONField(blank=True, null=True),
        ),
    ]
