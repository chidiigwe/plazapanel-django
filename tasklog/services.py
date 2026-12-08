from contextlib import contextmanager

from .models import ServerTask


def create_task(*, title, task_type=ServerTask.TaskType.OTHER, command='', created_by=None, status=ServerTask.Status.PENDING):
    """Create a server task audit record.

    Phase 5 records actions only. Future phases will use this helper before
    executing approved server actions.
    """
    return ServerTask.objects.create(
        title=title,
        task_type=task_type,
        command=command,
        created_by=created_by if getattr(created_by, 'is_authenticated', False) else None,
        status=status,
    )


@contextmanager
def task_context(*, title, task_type=ServerTask.TaskType.OTHER, command='', created_by=None):
    """Context manager for future safe command execution.

    Usage:
        with task_context(title='Create site', task_type='create_website', command='approved:create_site') as task:
            ...

    It marks the task as running, then success or failure. Do not use this for
    arbitrary shell commands; only approved actions should reach this layer.
    """
    task = create_task(title=title, task_type=task_type, command=command, created_by=created_by)
    task.mark_running()
    try:
        yield task
    except Exception as exc:
        task.mark_failed(error=str(exc))
        raise
    else:
        if not task.is_finished:
            task.mark_success(output='Completed successfully.')
