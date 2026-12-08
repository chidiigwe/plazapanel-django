from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse

from databases.models import DatabaseAccount
from websites.models import Website


class BackupJob(models.Model):
    class BackupType(models.TextChoices):
        FILES = 'files', 'Website files'
        DATABASE = 'database', 'Database'
        FULL = 'full', 'Full backup'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        RUNNING = 'running', 'Running'
        SUCCESS = 'success', 'Success'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'
        RESTORED = 'restored', 'Restored'

    website = models.ForeignKey(
        Website,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='backup_jobs',
        help_text='Website connected to this backup, if applicable.',
    )
    database = models.ForeignKey(
        DatabaseAccount,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='backup_jobs',
        help_text='Database connected to this backup, if applicable.',
    )
    backup_type = models.CharField(max_length=20, choices=BackupType.choices, default=BackupType.FULL)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    file_path = models.CharField(max_length=500, blank=True)
    file_size = models.PositiveBigIntegerField(default=0)
    checksum = models.CharField(max_length=128, blank=True)
    notes = models.TextField(blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='backup_jobs_created',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['backup_type', '-created_at']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['website', '-created_at']),
            models.Index(fields=['database', '-created_at']),
        ]

    def __str__(self):
        target = self.website.domain if self.website else (self.database.database_name if self.database else 'unassigned')
        return f'{self.get_backup_type_display()} backup for {target}'

    def clean(self):
        if self.backup_type == self.BackupType.FILES and not self.website:
            raise ValidationError({'website': 'A website is required for a website files backup.'})
        if self.backup_type == self.BackupType.DATABASE and not self.database:
            raise ValidationError({'database': 'A database is required for a database backup.'})
        if self.backup_type == self.BackupType.FULL and not (self.website or self.database):
            raise ValidationError('A full backup needs at least a website or a database.')
        if self.file_path:
            allowed_root = getattr(settings, 'PLAZAPANEL_BACKUP_ROOT', '/var/backups/plazapanel').rstrip('/') + '/'
            path = str(PurePosixPath(self.file_path))
            if not path.startswith(allowed_root):
                raise ValidationError({'file_path': f'Backup file path must stay under {allowed_root}.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('backups:detail', kwargs={'pk': self.pk})

    @property
    def target_label(self):
        if self.website and self.database:
            return f'{self.website.domain} + {self.database.database_name}'
        if self.website:
            return self.website.domain
        if self.database:
            return self.database.database_name
        return 'Unassigned'

    @property
    def status_class(self):
        return {
            self.Status.PENDING: 'status-pending',
            self.Status.RUNNING: 'status-running',
            self.Status.SUCCESS: 'status-success',
            self.Status.FAILED: 'status-failed',
            self.Status.CANCELLED: 'status-cancelled',
            self.Status.RESTORED: 'status-success',
        }.get(self.status, 'status-cancelled')

    @property
    def human_file_size(self):
        size = self.file_size or 0
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024 or unit == 'TB':
                return f'{size:.1f} {unit}' if unit != 'B' else f'{int(size)} B'
            size = size / 1024
