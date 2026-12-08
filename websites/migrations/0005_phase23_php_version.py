# Generated for PlazaPanel Phase 23

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('websites', '0003_managed_hosting_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='website',
            name='php_version',
            field=models.CharField(blank=True, default='8.3', help_text='Admin-facing PHP-FPM version used for PHP sites, WordPress, Laravel, CodeIgniter, and other PHP apps.', max_length=10),
        ),
        migrations.AddIndex(
            model_name='website',
            index=models.Index(fields=['php_version'], name='websites_we_php_ver_2d33_idx'),
        ),
    ]
