from django.conf import settings
from django.db import models


class Deployment(models.Model):
    website = models.ForeignKey('websites.Website', on_delete=models.PROTECT, related_name='django_deployments')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=12, default='deploy')
    status = models.CharField(max_length=12, default='pending', db_index=True)
    settings_module = models.CharField(max_length=180, blank=True)
    wsgi_module = models.CharField(max_length=180, blank=True)
    python_version = models.CharField(max_length=10, default='3.12')
    run_migrations = models.BooleanField(default=True)
    log = models.TextField(blank=True)
    release_path = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ['-pk']
