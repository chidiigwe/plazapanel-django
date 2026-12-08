# Phase 51: object-level access helpers imported for resource-view enforcement.
from datetime import timedelta
from django.contrib import messages
from core.permissions import owned_queryset, ssl_object_or_404, ssl_queryset
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from permissions.resource_access import resource_queryset_for_user, get_resource_or_403, ensure_object_access, ensure_destructive_access, ensure_server_file_access
from tasklog.models import ServerTask
from tasklog.services import create_task
from websites.models import Website
from .forms import SSLCertificateForm
from .models import SSLCertificate
from .provisioning import issue_certificate, renew_certificate, apply_force_https


def _ssl_task(*, title, task_type, command, request, output='', error='', success=True):
    task = create_task(title=title, task_type=task_type, command=command, created_by=request.user, status=ServerTask.Status.PENDING)
    task.mark_running()
    if success:
        task.mark_success(output=output)
    else:
        task.mark_failed(error=error, output=output)
    return task

@login_required
def index(request):
    certificates = ssl_queryset(SSLCertificate.objects.select_related('website', 'created_by'), request.user)
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    if query:
        certificates = certificates.filter(Q(domain__icontains=query) | Q(website__domain__icontains=query) | Q(issuer__icontains=query))
    if status:
        certificates = certificates.filter(status=status)
    paginator = Paginator(certificates, 12)
    page_obj = paginator.get_page(request.GET.get('page'))
    now = timezone.now()
    stats = {
        'total': ssl_queryset(SSLCertificate.objects.all(), request.user).count(),
        'active': ssl_queryset(SSLCertificate.objects.filter(status=SSLCertificate.Status.ACTIVE, expires_at__gt=now), request.user).count(),
        'expiring': ssl_queryset(SSLCertificate.objects.filter(status=SSLCertificate.Status.ACTIVE, expires_at__lte=now + timedelta(days=30), expires_at__gt=now), request.user).count(),
        'force_https': ssl_queryset(SSLCertificate.objects.filter(force_https=True), request.user).count(),
    }
    return render(request, 'sslmanager/index.html', {'active_nav': 'ssl', 'page_obj': page_obj, 'query': query, 'status': status, 'status_choices': SSLCertificate.Status.choices, 'stats': stats})

@login_required
def create(request):
    if request.method == 'POST':
        form = SSLCertificateForm(request.POST, user=request.user)
        if form.is_valid():
            cert = form.save(commit=False)
            cert.created_by = request.user
            cert.save()
            _ssl_task(title=f'Create SSL record for {cert.domain}', task_type=ServerTask.TaskType.ISSUE_SSL, command=f'phase10:create_ssl_record domain={cert.domain} website={cert.website.domain}', request=request, output='SSL certificate record created. No Certbot command was executed in Phase 10.')
            messages.success(request, f'SSL record for {cert.domain} was created.')
            return redirect(cert.get_absolute_url())
    else:
        initial = {}
        website_pk = request.GET.get('website')
        if website_pk and website_pk.isdigit():
            try:
                website = owned_queryset(Website.objects.all(), request.user).get(pk=int(website_pk))
                initial = {'website': website.pk, 'domain': website.domain, 'issuer': "Let's Encrypt"}
            except Website.DoesNotExist:
                pass
        form = SSLCertificateForm(initial=initial, user=request.user)
    return render(request, 'sslmanager/form.html', {'active_nav': 'ssl', 'form': form, 'mode': 'create'})

@login_required
def detail(request, pk):
    cert = ssl_object_or_404(SSLCertificate.objects.select_related('website', 'created_by'), request.user, pk=pk)
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'domain={cert.domain}'), request.user)[:10]
    return render(request, 'sslmanager/detail.html', {'active_nav': 'ssl', 'certificate': cert, 'tasks': tasks})

@login_required
def edit(request, pk):
    cert = ssl_object_or_404(SSLCertificate.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        form = SSLCertificateForm(request.POST, instance=cert, user=request.user)
        if form.is_valid():
            cert = form.save()
            _ssl_task(title=f'Update SSL record for {cert.domain}', task_type=ServerTask.TaskType.OTHER, command=f'phase10:update_ssl_record domain={cert.domain} website={cert.website.domain}', request=request, output='SSL record updated. No Certbot command was executed by the edit action.')
            messages.success(request, f'SSL record for {cert.domain} was updated.')
            return redirect(cert.get_absolute_url())
    else:
        form = SSLCertificateForm(instance=cert, user=request.user)
    return render(request, 'sslmanager/form.html', {'active_nav': 'ssl', 'form': form, 'certificate': cert, 'mode': 'edit'})

@login_required
def delete(request, pk):
    cert = ssl_object_or_404(SSLCertificate.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        domain = cert.domain
        website = cert.website
        cert.delete()
        if website:
            website.ssl_enabled = False
            website.force_https = False
            website.save(update_fields=['ssl_enabled', 'force_https', 'updated_at'])
        _ssl_task(title=f'Delete SSL record for {domain}', task_type=ServerTask.TaskType.OTHER, command=f'phase10:delete_ssl_record domain={domain}', request=request, output='SSL record deleted from PlazaPanel. No certificate files were removed in Phase 10.')
        messages.success(request, f'SSL record for {domain} was deleted.')
        return redirect('sslmanager:index')
    return render(request, 'sslmanager/confirm_delete.html', {'active_nav': 'ssl', 'certificate': cert})

@login_required
def issue(request, pk):
    cert = ssl_object_or_404(SSLCertificate.objects.select_related('website'), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(cert.get_absolute_url())
    cert.status = SSLCertificate.Status.PENDING
    cert.last_checked_at = timezone.now()
    cert.last_error = ''
    cert.save(update_fields=['status', 'last_checked_at', 'last_error', 'updated_at'])
    report = issue_certificate(cert)
    _ssl_task(
        title=f'Issue Let’s Encrypt SSL for {cert.domain}',
        task_type=ServerTask.TaskType.ISSUE_SSL,
        command=f'phase11:issue_ssl domain={cert.domain} website={cert.website.domain}',
        request=request,
        output=report.output,
        error=report.error,
        success=report.ok,
    )
    if report.ok:
        messages.success(request, f'Let’s Encrypt SSL was issued for {cert.domain}.')
    else:
        messages.error(request, f'SSL issuance failed for {cert.domain}: {report.error}')
    return redirect(cert.get_absolute_url())

@login_required
def renew(request, pk):
    cert = ssl_object_or_404(SSLCertificate.objects.select_related('website'), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(cert.get_absolute_url())
    report = renew_certificate(cert)
    _ssl_task(
        title=f'Renew SSL for {cert.domain}',
        task_type=ServerTask.TaskType.RENEW_SSL,
        command=f'phase11:renew_ssl domain={cert.domain} website={cert.website.domain}',
        request=request,
        output=report.output,
        error=report.error,
        success=report.ok,
    )
    if report.ok:
        messages.success(request, f'SSL renewal completed for {cert.domain}.')
    else:
        messages.error(request, f'SSL renewal failed for {cert.domain}: {report.error}')
    return redirect(cert.get_absolute_url())

@login_required
def toggle_force_https(request, pk):
    cert = ssl_object_or_404(SSLCertificate.objects.select_related('website'), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(cert.get_absolute_url())
    new_value = not cert.force_https
    report = apply_force_https(cert, force_https=new_value)
    cert.refresh_from_db()
    _ssl_task(
        title=f'Toggle force HTTPS for {cert.domain}',
        task_type=ServerTask.TaskType.OTHER,
        command=f'phase11:toggle_force_https domain={cert.domain} force_https={new_value}',
        request=request,
        output=report.output,
        error=report.error,
        success=report.ok,
    )
    if report.ok:
        messages.success(request, f'Force HTTPS is now {"enabled" if cert.force_https else "disabled"} for {cert.domain}.')
    else:
        messages.error(request, f'Force HTTPS update failed for {cert.domain}: {report.error}')
    return redirect(cert.get_absolute_url())



def _phase51_filter_queryset(request, queryset):
    """Phase 51 helper: filter queryset for current user without changing admin access."""
    return resource_queryset_for_user(request.user, queryset)


def _phase51_get_object(request, queryset, **lookup):
    """Phase 51 helper: fetch an object through object-level access rules."""
    return get_resource_or_403(request.user, queryset, **lookup)


def _phase51_require_destructive(request, obj=None):
    """Phase 51 helper: protect destructive actions."""
    return ensure_destructive_access(request.user, obj)

