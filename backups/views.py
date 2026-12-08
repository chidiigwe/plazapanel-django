# Phase 51: object-level access helpers imported for resource-view enforcement.
from django.contrib import messages
from core.permissions import backup_object_or_404, backup_queryset, owned_queryset
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from permissions.resource_access import resource_queryset_for_user, get_resource_or_403, ensure_object_access, ensure_destructive_access, ensure_server_file_access

from tasklog.models import ServerTask
from tasklog.services import create_task

from .forms import BackupJobForm, BackupRestoreForm
from .models import BackupJob
from .provisioning import execute_backup_job, restore_backup_job


def _task_success(*, title, task_type, command, request, output=''):
    task = create_task(
        title=title,
        task_type=task_type,
        command=command,
        created_by=request.user,
        status=ServerTask.Status.SUCCESS,
    )
    task.mark_success(output=output or 'Backup record action completed. No backup command was executed for this record action.')
    return task


@login_required
def index(request):
    backups = backup_queryset(BackupJob.objects.select_related('website', 'database', 'created_by'), request.user)
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    backup_type = request.GET.get('type', '').strip()

    if query:
        backups = backups.filter(
            Q(website__domain__icontains=query)
            | Q(database__database_name__icontains=query)
            | Q(file_path__icontains=query)
            | Q(checksum__icontains=query)
            | Q(notes__icontains=query)
        )
    if status:
        backups = backups.filter(status=status)
    if backup_type:
        backups = backups.filter(backup_type=backup_type)

    paginator = Paginator(backups, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    stats = {
        'total': backup_queryset(BackupJob.objects.all(), request.user).count(),
        'success': backup_queryset(BackupJob.objects.filter(status=BackupJob.Status.SUCCESS), request.user).count(),
        'pending': backup_queryset(BackupJob.objects.filter(status=BackupJob.Status.PENDING), request.user).count(),
        'failed': backup_queryset(BackupJob.objects.filter(status=BackupJob.Status.FAILED), request.user).count(),
    }

    return render(request, 'backups/index.html', {
        'active_nav': 'backups',
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'backup_type': backup_type,
        'status_choices': BackupJob.Status.choices,
        'type_choices': BackupJob.BackupType.choices,
        'stats': stats,
    })


@login_required
def create(request):
    if request.method == 'POST':
        form = BackupJobForm(request.POST, user=request.user)
        if form.is_valid():
            backup = form.save(commit=False)
            backup.created_by = request.user
            backup.save()
            task_type = {
                BackupJob.BackupType.FILES: ServerTask.TaskType.BACKUP_FILES,
                BackupJob.BackupType.DATABASE: ServerTask.TaskType.BACKUP_DATABASE,
                BackupJob.BackupType.FULL: ServerTask.TaskType.BACKUP_FILES,
            }.get(backup.backup_type, ServerTask.TaskType.OTHER)
            _task_success(
                title=f'Create {backup.get_backup_type_display()} backup record',
                task_type=task_type,
                command=f'phase13:create_backup_record backup_id={backup.pk} type={backup.backup_type} target={backup.target_label}',
                request=request,
                output='Backup record created. Use Run Backup Now to execute real file/database backup when provisioning is enabled.',
            )
            messages.success(request, 'Backup record was created. Open the backup detail page and use Run Backup Now when backup provisioning is enabled.')
            return redirect(backup.get_absolute_url())
    else:
        form = BackupJobForm(initial={'status': BackupJob.Status.PENDING}, user=request.user)

    return render(request, 'backups/form.html', {
        'active_nav': 'backups',
        'form': form,
        'mode': 'create',
    })


@login_required
def detail(request, pk):
    backup = backup_object_or_404(BackupJob.objects.select_related('website', 'database', 'created_by'), request.user, pk=pk)
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'backup_id={backup.pk}'), request.user)[:10]
    return render(request, 'backups/detail.html', {
        'active_nav': 'backups',
        'backup': backup,
        'tasks': tasks,
    })


@login_required
def edit(request, pk):
    backup = backup_object_or_404(BackupJob.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        form = BackupJobForm(request.POST, instance=backup, user=request.user)
        if form.is_valid():
            backup = form.save()
            _task_success(
                title=f'Update backup record #{backup.pk}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase13:update_backup_record backup_id={backup.pk} type={backup.backup_type} target={backup.target_label}',
                request=request,
                output='Backup record updated. No server command was executed.',
            )
            messages.success(request, 'Backup record was updated.')
            return redirect(backup.get_absolute_url())
    else:
        form = BackupJobForm(instance=backup, user=request.user)
    return render(request, 'backups/form.html', {
        'active_nav': 'backups',
        'form': form,
        'backup': backup,
        'mode': 'edit',
    })


@login_required
def delete(request, pk):
    backup = backup_object_or_404(BackupJob.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        backup_id = backup.pk
        label = backup.target_label
        backup.delete()
        _task_success(
            title=f'Delete backup record #{backup_id}',
            task_type=ServerTask.TaskType.OTHER,
            command=f'phase13:delete_backup_record backup_id={backup_id} target={label}',
            request=request,
            output='Backup record deleted from PlazaPanel. Existing backup archive files on disk were not removed.',
        )
        messages.success(request, f'Backup record #{backup_id} was deleted.')
        return redirect('backups:index')
    return render(request, 'backups/confirm_delete.html', {
        'active_nav': 'backups',
        'backup': backup,
    })


@login_required
def run(request, pk):
    backup = backup_object_or_404(BackupJob.objects.select_related('website', 'database'), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(backup.get_absolute_url())
    try:
        execute_backup_job(backup, created_by=request.user)
    except Exception as exc:
        messages.error(request, f'Backup failed: {exc}')
    else:
        messages.success(request, 'Backup completed successfully. The file path, size, and checksum were recorded.')
    return redirect(backup.get_absolute_url())


@login_required
def download(request, pk):
    backup = backup_object_or_404(BackupJob.objects.all(), request.user, pk=pk)
    if backup.status not in {BackupJob.Status.SUCCESS, BackupJob.Status.RESTORED} or not backup.file_path:
        messages.warning(request, 'This backup is not ready for download yet.')
        return redirect(backup.get_absolute_url())

    from pathlib import Path
    from django.conf import settings

    backup_root = Path(getattr(settings, 'PLAZAPANEL_BACKUP_ROOT', '/var/backups/plazapanel')).resolve()
    path = Path(backup.file_path).resolve()
    try:
        path.relative_to(backup_root)
    except ValueError:
        messages.error(request, 'Blocked unsafe backup path. The file must be under the configured backup root.')
        return redirect(backup.get_absolute_url())

    if not path.exists() or not path.is_file():
        messages.warning(request, 'The backup file no longer exists on disk.')
        return redirect(backup.get_absolute_url())

    return FileResponse(path.open('rb'), as_attachment=True, filename=path.name)


@login_required
def restore(request, pk):
    backup = backup_object_or_404(BackupJob.objects.select_related('website', 'database'), request.user, pk=pk)
    if not request.user.is_staff and not request.user.is_superuser:
        messages.error(request, 'Restore actions are restricted to Website Plaza staff.')
        return redirect(backup.get_absolute_url())
    if backup.status not in {BackupJob.Status.SUCCESS, BackupJob.Status.RESTORED}:
        messages.warning(request, 'Only successful or previously restored backup files can be restored.')
        return redirect(backup.get_absolute_url())
    if request.method == 'POST':
        form = BackupRestoreForm(request.POST)
        if form.is_valid():
            try:
                restore_backup_job(
                    backup,
                    created_by=request.user,
                    create_safety_backup=form.cleaned_data.get('create_safety_backup', True),
                )
            except Exception as exc:
                messages.error(request, f'Restore failed: {exc}')
            else:
                messages.success(request, 'Backup restore completed successfully. A task-log entry was recorded.')
            return redirect(backup.get_absolute_url())
    else:
        form = BackupRestoreForm(initial={'create_safety_backup': True})
    return render(request, 'backups/restore_confirm.html', {
        'active_nav': 'backups',
        'backup': backup,
        'form': form,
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

