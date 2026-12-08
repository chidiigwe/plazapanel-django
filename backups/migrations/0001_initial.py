# Generated for PlazaPanel Phase 12
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('websites', '0002_phase7_provisioning_fields'),
        ('databases', '0002_phase9_mariadb_fields'),
    ]

    operations = [
        migrations.CreateModel(
            name='BackupJob',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('backup_type', models.CharField(choices=[('files', 'Website files'), ('database', 'Database'), ('full', 'Full backup')], default='full', max_length=20)),
                ('status', models.CharField(choices=[('pending', 'Pending'), ('running', 'Running'), ('success', 'Success'), ('failed', 'Failed'), ('cancelled', 'Cancelled'), ('restored', 'Restored')], db_index=True, default='pending', max_length=20)),
                ('file_path', models.CharField(blank=True, max_length=500)),
                ('file_size', models.PositiveBigIntegerField(default=0)),
                ('checksum', models.CharField(blank=True, max_length=128)),
                ('notes', models.TextField(blank=True)),
                ('started_at', models.DateTimeField(blank=True, null=True)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='backup_jobs_created', to=settings.AUTH_USER_MODEL)),
                ('database', models.ForeignKey(blank=True, help_text='Database connected to this backup, if applicable.', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='backup_jobs', to='databases.databaseaccount')),
                ('website', models.ForeignKey(blank=True, help_text='Website connected to this backup, if applicable.', null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='backup_jobs', to='websites.website')),
            ],
            options={
                'ordering': ['-created_at'],
                'indexes': [models.Index(fields=['backup_type', '-created_at'], name='backups_bac_backup_832ce6_idx'), models.Index(fields=['status', '-created_at'], name='backups_bac_status_d5b6b8_idx'), models.Index(fields=['website', '-created_at'], name='backups_bac_website_a5e69d_idx'), models.Index(fields=['database', '-created_at'], name='backups_bac_databas_313765_idx')],
            },
        ),
    ]
