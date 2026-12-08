# Generated for PlazaPanel Phase 33

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("clientportal", "0002_rename_clientporta_status_5c5868_idx_clientporta_status_a25f3a_idx_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("websites", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="WebsiteAccess",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("role", models.CharField(choices=[("owner", "Owner"), ("manager", "Manager"), ("viewer", "Viewer")], default="owner", max_length=20)),
                ("can_create_support_requests", models.BooleanField(default=True)),
                ("can_view_technical_summary", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("notes", models.TextField(blank=True)),
                ("granted_at", models.DateTimeField(auto_now_add=True)),
                ("granted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="granted_website_accesses", to=settings.AUTH_USER_MODEL)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="website_accesses", to=settings.AUTH_USER_MODEL)),
                ("website", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="client_accesses", to="websites.website")),
            ],
            options={
                "ordering": ["website__domain", "user__username"],
                "unique_together": {("user", "website")},
            },
        ),
        migrations.AddIndex(
            model_name="websiteaccess",
            index=models.Index(fields=["user", "is_active"], name="clientporta_user_id_4ef20d_idx"),
        ),
        migrations.AddIndex(
            model_name="websiteaccess",
            index=models.Index(fields=["website", "is_active"], name="clientporta_website_f29f27_idx"),
        ),
    ]
