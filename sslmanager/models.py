from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from websites.models import Website, normalize_domain, validate_domain


class SSLCertificate(models.Model):
    class Status(models.TextChoices):
        NOT_ISSUED = 'not_issued', 'Not issued'
        PENDING = 'pending', 'Pending'
        ACTIVE = 'active', 'Active'
        EXPIRED = 'expired', 'Expired'
        FAILED = 'failed', 'Failed'
        REVOKED = 'revoked', 'Revoked'

    website = models.OneToOneField(Website, on_delete=models.CASCADE, related_name='ssl_certificate')
    domain = models.CharField(max_length=253, validators=[validate_domain], db_index=True)
    issuer = models.CharField(max_length=120, blank=True, default="Let's Encrypt")
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.NOT_ISSUED, db_index=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    auto_renew = models.BooleanField(default=True)
    force_https = models.BooleanField(default=False)
    certificate_path = models.CharField(max_length=255, blank=True)
    private_key_path = models.CharField(max_length=255, blank=True)
    last_checked_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='ssl_certificates_created')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['domain']
        indexes = [models.Index(fields=['status', 'expires_at'], name='sslmanager_status_exp_idx'), models.Index(fields=['auto_renew']), models.Index(fields=['force_https'])]

    def __str__(self):
        return f'{self.domain} SSL ({self.get_status_display()})'

    def clean(self):
        if self.website_id and not self.domain:
            self.domain = self.website.domain
        self.domain = normalize_domain(self.domain)
        validate_domain(self.domain)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('sslmanager:detail', kwargs={'pk': self.pk})

    @property
    def status_label(self):
        if self.expires_at and self.expires_at < timezone.now() and self.status == self.Status.ACTIVE:
            return 'Expired'
        return self.get_status_display()

    @property
    def status_class(self):
        if self.status == self.Status.ACTIVE and not self.is_expired:
            return 'status-success'
        if self.status == self.Status.PENDING:
            return 'status-pending'
        if self.status in {self.Status.FAILED, self.Status.EXPIRED, self.Status.REVOKED} or self.is_expired:
            return 'status-failed'
        return 'status-cancelled'

    @property
    def is_expired(self):
        return bool(self.expires_at and self.expires_at < timezone.now())

    @property
    def days_until_expiry(self):
        if not self.expires_at:
            return None
        return (self.expires_at - timezone.now()).days
