# Generated for PlazaPanel Phase 5

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ServerTask',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('title', models.CharField(max_length=220)),
                ('task_type', models.CharField(choices=[('create_website', 'Create website'), ('disable_website', 'Disable website'), ('suspend_website', 'Suspend website'), ('delete_website', 'Delete website'), ('create_database', 'Create database'), ('delete_database', 'Delete database'), ('issue_ssl', 'Issue SSL certificate'), ('renew_ssl', 'Renew SSL certificate'), ('backup_files', 'Backup website files'), ('backup_database', 'Backup database'), ('restore_backup', 'Restore backup'), ('restart_service', 'Restart service'), ('server_check', 'Server check'), ('other', 'Other')], default='other', max_length=50)),
                ('command', models.TextField(blank=True, help_text='The approved command or action attempted. Never store sensitive passwords here.')),
                ('status', models.CharField(choices=[('pending', 'Pending'), ('running', 'Running'), ('success', 'Success'), ('failed', 'Failed'), ('cancelled', 'Cancelled')], db_index=True, default='pending', max_length=20)),
                ('output', models.TextField(blank=True)),
                ('error', models.TextField(blank=True)),
                ('started_at', models.DateTimeField(blank=True, null=True)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='server_tasks', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at'],
            },
        ),
        migrations.AddIndex(
            model_name='servertask',
            index=models.Index(fields=['status', '-created_at'], name='tasklog_ser_status_1e2ec2_idx'),
        ),
        migrations.AddIndex(
            model_name='servertask',
            index=models.Index(fields=['task_type', '-created_at'], name='tasklog_ser_task_ty_c47f69_idx'),
        ),
    ]
