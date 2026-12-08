from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone


class ServerTask(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        RUNNING = 'running', 'Running'
        SUCCESS = 'success', 'Success'
        FAILED = 'failed', 'Failed'
        CANCELLED = 'cancelled', 'Cancelled'

    class TaskType(models.TextChoices):
        CREATE_WEBSITE = 'create_website', 'Create website'
        DISABLE_WEBSITE = 'disable_website', 'Disable website'
        SUSPEND_WEBSITE = 'suspend_website', 'Suspend website'
        DELETE_WEBSITE = 'delete_website', 'Delete website'
        CREATE_DATABASE = 'create_database', 'Create database'
        DELETE_DATABASE = 'delete_database', 'Delete database'
        ISSUE_SSL = 'issue_ssl', 'Issue SSL certificate'
        RENEW_SSL = 'renew_ssl', 'Renew SSL certificate'
        BACKUP_FILES = 'backup_files', 'Backup website files'
        BACKUP_DATABASE = 'backup_database', 'Backup database'
        RESTORE_BACKUP = 'restore_backup', 'Restore backup'
        RESTART_SERVICE = 'restart_service', 'Restart service'
        SERVER_CHECK = 'server_check', 'Server check'
        OTHER = 'other', 'Other'

    title = models.CharField(max_length=220)
    task_type = models.CharField(max_length=50, choices=TaskType.choices, default=TaskType.OTHER)
    command = models.TextField(blank=True, help_text='The approved command or action attempted. Never store sensitive passwords here.')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    output = models.TextField(blank=True)
    error = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='server_tasks',
    )
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at'], name='tasklog_ser_status_1e2ec2_idx'),
            models.Index(fields=['task_type', '-created_at'], name='tasklog_ser_task_ty_c47f69_idx'),
        ]

    def __str__(self):
        return f'{self.title} ({self.get_status_display()})'

    def get_absolute_url(self):
        return reverse('tasklog:detail', kwargs={'pk': self.pk})

    @property
    def ok(self):
        """Backward-compatible success flag for older installer/service code."""
        return self.status == self.Status.SUCCESS

    @property
    def duration(self):
        if not self.started_at:
            return None
        end = self.completed_at or timezone.now()
        return end - self.started_at

    @property
    def is_finished(self):
        return self.status in {
            self.Status.SUCCESS,
            self.Status.FAILED,
            self.Status.CANCELLED,
        }

    def mark_running(self):
        self.status = self.Status.RUNNING
        self.started_at = timezone.now()
        self.save(update_fields=['status', 'started_at', 'updated_at'])

    def mark_success(self, output=''):
        self.status = self.Status.SUCCESS
        self.output = output
        self.completed_at = timezone.now()
        if not self.started_at:
            self.started_at = self.completed_at
        self.save(update_fields=['status', 'output', 'started_at', 'completed_at', 'updated_at'])

    def mark_failed(self, error='', output=''):
        self.status = self.Status.FAILED
        self.error = error
        self.output = output
        self.completed_at = timezone.now()
        if not self.started_at:
            self.started_at = self.completed_at
        self.save(update_fields=['status', 'error', 'output', 'started_at', 'completed_at', 'updated_at'])

    def mark_cancelled(self, reason=''):
        self.status = self.Status.CANCELLED
        self.error = reason
        self.completed_at = timezone.now()
        if not self.started_at:
            self.started_at = self.completed_at
        self.save(update_fields=['status', 'error', 'started_at', 'completed_at', 'updated_at'])
