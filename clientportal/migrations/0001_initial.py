# Generated for PlazaPanel Phase 32

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("websites", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="SupportRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_type", models.CharField(choices=[("general", "General support"), ("content_update", "Content update"), ("technical", "Technical issue"), ("domain_dns", "Domain/DNS"), ("email", "Email support"), ("billing", "Billing/account"), ("security", "Security concern"), ("other", "Other")], default="general", max_length=40)),
                ("priority", models.CharField(choices=[("low", "Low"), ("normal", "Normal"), ("high", "High"), ("urgent", "Urgent")], default="normal", max_length=20)),
                ("status", models.CharField(choices=[("open", "Open"), ("in_progress", "In progress"), ("waiting_client", "Waiting for client"), ("resolved", "Resolved"), ("closed", "Closed")], default="open", max_length=30)),
                ("subject", models.CharField(max_length=180)),
                ("message", models.TextField()),
                ("admin_response", models.TextField(blank=True)),
                ("client_can_view", models.BooleanField(default=True)),
                ("resolved_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="support_requests", to=settings.AUTH_USER_MODEL)),
                ("website", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="support_requests", to="websites.website")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(model_name="supportrequest", index=models.Index(fields=["status", "created_at"], name="clientporta_status_5c5868_idx")),
        migrations.AddIndex(model_name="supportrequest", index=models.Index(fields=["request_type", "created_at"], name="clientporta_request_776274_idx")),
        migrations.AddIndex(model_name="supportrequest", index=models.Index(fields=["priority", "created_at"], name="clientporta_priorit_327976_idx")),
    ]
