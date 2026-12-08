from django.conf import settings
from django.db import models
from django.urls import reverse


class WebsiteAccess(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MANAGER = "manager", "Manager"
        VIEWER = "viewer", "Viewer"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="website_accesses",
    )
    website = models.ForeignKey(
        "websites.Website",
        on_delete=models.CASCADE,
        related_name="client_accesses",
    )
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.OWNER)
    can_create_support_requests = models.BooleanField(default=True)
    can_view_technical_summary = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    notes = models.TextField(blank=True)

    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="granted_website_accesses",
    )
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["website__domain", "user__username"]
        unique_together = [("user", "website")]
        verbose_name = "Website access"
        verbose_name_plural = "Website access"
        indexes = [
            models.Index(fields=["user", "is_active"]),
            models.Index(fields=["website", "is_active"]),
        ]

    def __str__(self):
        return f"{self.user} → {self.website} ({self.get_role_display()})"


class SupportRequest(models.Model):
    class RequestType(models.TextChoices):
        GENERAL = "general", "General support"
        CONTENT_UPDATE = "content_update", "Content update"
        TECHNICAL = "technical", "Technical issue"
        DOMAIN_DNS = "domain_dns", "Domain/DNS"
        EMAIL = "email", "Email support"
        BILLING = "billing", "Billing/account"
        SECURITY = "security", "Security concern"
        OTHER = "other", "Other"

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In progress"
        WAITING_CLIENT = "waiting_client", "Waiting for client"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    website = models.ForeignKey(
        "websites.Website",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="support_requests",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="support_requests",
    )

    request_type = models.CharField(max_length=40, choices=RequestType.choices, default=RequestType.GENERAL)
    priority = models.CharField(max_length=20, choices=Priority.choices, default=Priority.NORMAL)
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.OPEN)

    subject = models.CharField(max_length=180)
    message = models.TextField()
    admin_response = models.TextField(blank=True)

    client_can_view = models.BooleanField(default=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            models.Index(fields=["request_type", "created_at"]),
            models.Index(fields=["priority", "created_at"]),
        ]

    def __str__(self):
        return f"{self.subject} ({self.get_status_display()})"

    def get_absolute_url(self):
        return reverse("clientportal:request_detail", args=[self.pk])
