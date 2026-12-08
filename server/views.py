from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .services import get_server_info_items, get_server_metrics, get_service_statuses, get_plazapanel_service_status
from .readiness import build_runtime_readiness, summarize_readiness
from .php_versions import discover_php_versions, default_php_version


@login_required
def overview(request):
    metrics = get_server_metrics()
    items = get_server_info_items(metrics)
    services = get_service_statuses()
    return render(request, 'server/overview.html', {
        'active_nav': 'server',
        'items': items,
        'services': services,
        'metrics': metrics,
    })


@login_required
def readiness(request):
    groups = build_runtime_readiness()
    summary = summarize_readiness(groups)
    return render(request, 'server/readiness.html', {
        'active_nav': 'readiness',
        'groups': groups,
        'summary': summary,
    })


@login_required
def php_versions(request):
    versions = discover_php_versions()
    usable_count = sum(1 for version in versions if version.is_usable_for_sites)
    return render(request, 'server/php_versions.html', {
        'active_nav': 'php_versions',
        'versions': versions,
        'default_php_version': default_php_version(),
        'usable_count': usable_count,
        'total_count': len(versions),
    })


@login_required
def service_status(request):
    panel_service = get_plazapanel_service_status()
    return render(request, 'server/service_status.html', {
        'active_nav': 'service_status',
        'panel_service': panel_service,
    })
