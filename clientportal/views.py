from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.urls import reverse
from django.http import HttpResponseRedirect

from permissions.enforcement import filter_queryset_for_user, is_panel_staff


@login_required
def index(request):
    """Client portal index route. Redirect to dashboard."""
    return HttpResponseRedirect(reverse("clientportal:dashboard"))


@login_required
def dashboard(request):
    """Client-safe dashboard showing owned resources for clients and all resources for staff/admin."""
    context = {
        "is_panel_staff": is_panel_staff(request.user),
        "websites": [],
        "databases": [],
        "ssl_certificates": [],
        "backups": [],
    }

    try:
        from websites.models import Website
        context["websites"] = filter_queryset_for_user(request.user, Website.objects.all()).order_by("domain")[:25]
    except Exception:
        context["websites"] = []

    try:
        from databases.models import DatabaseAccount
        context["databases"] = filter_queryset_for_user(request.user, DatabaseAccount.objects.all()).order_by("database_name")[:25]
    except Exception:
        context["databases"] = []

    try:
        from sslmanager.models import SSLCertificate
        context["ssl_certificates"] = filter_queryset_for_user(request.user, SSLCertificate.objects.all()).order_by("domain")[:25]
    except Exception:
        context["ssl_certificates"] = []

    try:
        from backups.models import BackupJob
        context["backups"] = filter_queryset_for_user(request.user, BackupJob.objects.all()).order_by("-created_at")[:25]
    except Exception:
        context["backups"] = []

    return render(request, "clientportal/dashboard.html", context)
