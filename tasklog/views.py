# Phase 51: object-level access helpers imported for resource-view enforcement.
from django.contrib.auth.decorators import login_required
from core.permissions import owned_object_or_404, owned_queryset
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from permissions.resource_access import resource_queryset_for_user, get_resource_or_403, ensure_object_access, ensure_destructive_access, ensure_server_file_access

from .models import ServerTask


@login_required
def index(request):
    tasks = owned_queryset(ServerTask.objects.select_related('created_by').all(), request.user)
    selected_status = request.GET.get('status', '').strip()
    selected_type = request.GET.get('type', '').strip()
    q = request.GET.get('q', '').strip()

    if selected_status:
        tasks = tasks.filter(status=selected_status)
    if selected_type:
        tasks = tasks.filter(task_type=selected_type)
    if q:
        tasks = tasks.filter(Q(title__icontains=q) | Q(command__icontains=q))

    counts = owned_queryset(ServerTask.objects.all(), request.user).values('status').annotate(total=Count('id'))
    status_counts = {item['status']: item['total'] for item in counts}

    paginator = Paginator(tasks, 20)
    page_obj = paginator.get_page(request.GET.get('page'))

    return render(request, 'tasklog/index.html', {
        'active_nav': 'tasks',
        'page_obj': page_obj,
        'tasks': page_obj.object_list,
        'status_choices': ServerTask.Status.choices,
        'type_choices': ServerTask.TaskType.choices,
        'selected_status': selected_status,
        'selected_type': selected_type,
        'q': q,
        'status_counts': status_counts,
        'total_tasks': owned_queryset(ServerTask.objects.all(), request.user).count(),
        'pending_count': status_counts.get(ServerTask.Status.PENDING, 0),
        'running_count': status_counts.get(ServerTask.Status.RUNNING, 0),
        'success_count': status_counts.get(ServerTask.Status.SUCCESS, 0),
        'failed_count': status_counts.get(ServerTask.Status.FAILED, 0),
    })


@login_required
def detail(request, pk):
    task = owned_object_or_404(ServerTask.objects.select_related('created_by'), request.user, pk=pk)
    return render(request, 'tasklog/detail.html', {
        'active_nav': 'tasks',
        'task': task,
    })



def _phase51_filter_queryset(request, queryset):
    """Phase 51 helper: filter queryset for current user without changing admin access."""
    return resource_queryset_for_user(request.user, queryset)


def _phase51_get_object(request, queryset, **lookup):
    """Phase 51 helper: fetch an object through object-level access rules."""
    return get_resource_or_403(request.user, queryset, **lookup)


def _phase51_require_destructive(request, obj=None):
    """Phase 51 helper: protect destructive actions."""
    return ensure_destructive_access(request.user, obj)

