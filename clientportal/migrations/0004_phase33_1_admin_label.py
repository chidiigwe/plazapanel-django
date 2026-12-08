# Generated for PlazaPanel Phase 34

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("clientportal", "0003_phase33_website_access"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="websiteaccess",
            options={
                "ordering": ["website__domain", "user__username"],
                "verbose_name": "Website access",
                "verbose_name_plural": "Website access",
            },
        ),
    ]
