from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('websites', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='website',
            name='is_provisioned',
            field=models.BooleanField(default=False, help_text='True after PlazaPanel has created the site files/config on the server.'),
        ),
        migrations.AddField(
            model_name='website',
            name='provisioned_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='website',
            name='nginx_config_path',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='website',
            name='nginx_enabled_path',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddIndex(
            model_name='website',
            index=models.Index(fields=['is_provisioned'], name='websites_we_is_prov_4d0c2a_idx'),
        ),
    ]
