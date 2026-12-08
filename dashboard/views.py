from django.contrib.auth.decorators import login_required
from core.permissions import backup_queryset, database_queryset, owned_queryset, ssl_queryset
from django.shortcuts import redirect, render

from server.services import get_server_metrics, get_service_statuses
from tasklog.models import ServerTask
from websites.models import Website
from databases.models import DatabaseAccount
from sslmanager.models import SSLCertificate
from backups.models import BackupJob


def landing_redirect(request):
    if request.user.is_authenticated:
        return redirect('dashboard:home')
    return redirect('accounts:login')


@login_required
def home(request):
    metrics = get_server_metrics()
    services = get_service_statuses()
    active_services = sum(1 for service in services if service.is_active)
    task_qs = owned_queryset(ServerTask.objects.all(), request.user)
    website_qs = owned_queryset(Website.objects.all(), request.user)
    database_qs = database_queryset(DatabaseAccount.objects.all(), request.user)
    ssl_qs = ssl_queryset(SSLCertificate.objects.all(), request.user)
    backup_qs = backup_queryset(BackupJob.objects.all(), request.user)

    total_tasks = task_qs.count()
    total_websites = website_qs.count()
    active_websites = website_qs.filter(is_active=True, is_suspended=False).count()
    total_databases = database_qs.count()
    active_databases = database_qs.filter(is_active=True).count()
    total_ssl = ssl_qs.count()
    active_ssl = ssl_qs.filter(status=SSLCertificate.Status.ACTIVE).count()
    total_backups = backup_qs.count()
    successful_backups = backup_qs.filter(status=BackupJob.Status.SUCCESS).count()
    failed_tasks = task_qs.filter(status=ServerTask.Status.FAILED).count()
    recent_tasks = task_qs.select_related('created_by')[:5]

    cards = [
        {
            'label': 'Websites',
            'value': str(total_websites),
            'description': 'Managed site records on this VPS',
            'trend': f'{active_websites} active website record(s)',
            'href': 'websites:index',
        },
        {
            'label': 'Databases',
            'value': str(total_databases),
            'description': 'MariaDB database credential records',
            'trend': f'{active_databases} active database record(s)',
            'href': 'databases:index',
        },
        {
            'label': 'SSL Certificates',
            'value': str(total_ssl),
            'description': 'Let’s Encrypt certificate records',
            'trend': f'{active_ssl} active SSL record(s)',
            'href': 'sslmanager:index',
        },
        {
            'label': 'Backups',
            'value': str(total_backups),
            'description': 'File, database, and full backup records',
            'trend': f'{successful_backups} successful backup record(s)',
            'href': 'backups:index',
        },
        {
            'label': 'Task Logs',
            'value': str(total_tasks),
            'description': 'Audited server actions',
            'trend': f'{failed_tasks} failed task(s)',
            'href': 'tasklog:index',
        },
        {
            'label': 'CPU Usage',
            'value': f"{metrics['cpu_percent']}%",
            'description': 'Current read-only CPU load',
            'trend': f"{metrics['cpu_count']} logical CPU(s) detected",
            'href': 'server:overview',
        },
        {
            'label': 'RAM Usage',
            'value': f"{metrics['memory_percent']}%",
            'description': f"{metrics['memory_used']} of {metrics['memory_total']} used",
            'trend': 'Read-only server metric',
            'href': 'server:overview',
        },
        {
            'label': 'Disk Usage',
            'value': f"{metrics['disk_percent']}%",
            'description': f"{metrics['disk_free']} free on {metrics['disk_path']}",
            'trend': 'Read-only server metric',
            'href': 'server:overview',
        },
        {
            'label': 'Services Active',
            'value': str(active_services),
            'description': 'Nginx/Apache, MariaDB, PHP-FPM checks',
            'trend': 'Open Server page for details',
            'href': 'server:overview',
        },
    ]

    modules = [
        {
            'title': 'Website Manager',
            'description': 'Create and organize static or PHP websites. Safe Nginx provisioning is available when provisioning is enabled.',
            'status': 'MVP ready',
            'href': 'websites:index',
        },
        {
            'title': 'Database Manager',
            'description': 'Create database records, generate secure credentials, and assign databases to websites.',
            'status': 'MVP ready',
            'href': 'databases:index',
        },
        {
            'title': 'SSL Manager',
            'description': 'Track SSL certificate records, expiry dates, renewal preference, and force HTTPS controls.',
            'status': 'MVP ready',
            'href': 'sslmanager:index',
        },
        {
            'title': 'Backup Manager',
            'description': 'Create and track file, database, and full-backup records with downloads and restore placeholders.',
            'status': 'MVP ready',
            'href': 'backups:index',
        },
        {
            'title': 'Server File Manager',
            'description': 'Super-admin filesystem browser for local VPS paths such as /etc, /var, /home, /opt, /usr/local, and /root.',
            'status': 'Superuser',
            'href': 'serverfiles:browser',
            'superuser_only': True,
        },
    ]

    if not request.user.is_superuser:
        modules = [module for module in modules if not module.get('superuser_only')]

    if recent_tasks:
        recent_activity = [
            {'title': task.title, 'status': task.status, 'time': task.created_at.strftime('%b %d, %H:%M')}
            for task in recent_tasks
        ]
    else:
        recent_activity = [
            {'title': 'MVP release candidate assembled', 'status': 'success', 'time': 'Now'},
            {'title': 'Real provisioning remains disabled by default', 'status': 'pending', 'time': 'Safety rule'},
            {'title': 'Installer and production hardening are available', 'status': 'success', 'time': 'Phase 18'},
        ]

    return render(request, 'dashboard/home.html', {
        'active_nav': 'dashboard',
        'cards': cards,
        'modules': modules,
        'recent_activity': recent_activity,
        'metrics': metrics,
        'services': services,
        'active_services': active_services,
        'total_tasks': total_tasks,
        'failed_tasks': failed_tasks,
    })
