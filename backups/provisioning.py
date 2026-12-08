import gzip
import hashlib
import os
import shutil
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from server.command_runner import ProvisioningDisabled, provisioning_enabled, run_command
from tasklog.models import ServerTask
from tasklog.services import create_task

from .models import BackupJob


class BackupProvisioningError(RuntimeError):
    """Raised when an approved backup action cannot be completed safely."""


@dataclass
class BackupExecutionResult:
    file_path: str
    file_size: int
    checksum: str
    output: str


def backup_provisioning_enabled() -> bool:
    return provisioning_enabled() and bool(getattr(settings, 'PLAZAPANEL_BACKUP_PROVISIONING_ENABLED', False))


def require_backup_provisioning_enabled():
    if not backup_provisioning_enabled():
        raise ProvisioningDisabled(
            'Real backup execution is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True and '
            'PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True only inside a safe LXD container or test VPS.'
        )


def _backup_root() -> Path:
    root = Path(getattr(settings, 'PLAZAPANEL_BACKUP_ROOT', '/var/backups/plazapanel')).resolve()
    return root


def _web_root() -> Path:
    return Path(getattr(settings, 'PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel')).resolve()


def _ensure_under(path: Path, allowed_root: Path, label: str):
    resolved = path.resolve()
    allowed = allowed_root.resolve()
    try:
        resolved.relative_to(allowed)
    except ValueError as exc:
        raise BackupProvisioningError(f'{label} must stay under {allowed}.') from exc
    return resolved


def _safe_target_name(backup: BackupJob) -> str:
    if backup.website:
        return backup.website.domain.replace('/', '').replace('..', '')
    if backup.database:
        return backup.database.database_name.replace('/', '').replace('..', '')
    return f'backup-{backup.pk}'


def _timestamp() -> str:
    return timezone.now().strftime('%Y%m%d-%H%M%S')


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _update_backup_success(backup: BackupJob, result: BackupExecutionResult):
    backup.file_path = result.file_path
    backup.file_size = result.file_size
    backup.checksum = result.checksum
    backup.status = BackupJob.Status.SUCCESS
    backup.completed_at = timezone.now()
    if not backup.started_at:
        backup.started_at = backup.completed_at
    backup.save(update_fields=['file_path', 'file_size', 'checksum', 'status', 'started_at', 'completed_at', 'updated_at'])


def _update_backup_failed(backup: BackupJob):
    backup.status = BackupJob.Status.FAILED
    backup.completed_at = timezone.now()
    if not backup.started_at:
        backup.started_at = backup.completed_at
    backup.save(update_fields=['status', 'started_at', 'completed_at', 'updated_at'])


def _mark_backup_running(backup: BackupJob):
    backup.status = BackupJob.Status.RUNNING
    backup.started_at = timezone.now()
    backup.completed_at = None
    backup.save(update_fields=['status', 'started_at', 'completed_at', 'updated_at'])


def _task_type_for_backup(backup: BackupJob):
    if backup.backup_type == BackupJob.BackupType.DATABASE:
        return ServerTask.TaskType.BACKUP_DATABASE
    return ServerTask.TaskType.BACKUP_FILES


def _create_task(backup: BackupJob, *, created_by=None) -> ServerTask:
    return create_task(
        title=f'Run {backup.get_backup_type_display()} backup #{backup.pk}',
        task_type=_task_type_for_backup(backup),
        command=f'backup:run backup_id={backup.pk} type={backup.backup_type} target={backup.target_label}',
        created_by=created_by,
        status=ServerTask.Status.PENDING,
    )


def _site_archive(backup: BackupJob, destination: Path) -> str:
    if not backup.website:
        raise BackupProvisioningError('A website is required for a website-files backup.')

    document_root = Path(backup.website.document_root).resolve()
    _ensure_under(document_root, _web_root(), 'Website document root')
    if not document_root.exists() or not document_root.is_dir():
        raise BackupProvisioningError(f'Website document root does not exist: {document_root}')

    destination.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(destination, 'w:gz') as tar:
        tar.add(document_root, arcname='public_html')
    return f'Archived website files from {document_root}.'


def _database_dump(backup: BackupJob, destination: Path) -> str:
    if not backup.database:
        raise BackupProvisioningError('A database record is required for a database backup.')

    database = backup.database
    password = database.get_password()
    if not password:
        raise BackupProvisioningError('This database record has no stored password. Generate/reset the database password first.')

    destination.parent.mkdir(parents=True, exist_ok=True)
    host = database.database_host or getattr(settings, 'PLAZAPANEL_MARIADB_HOST', 'localhost')
    port = str(getattr(settings, 'PLAZAPANEL_MARIADB_PORT', '3306'))
    cmd = [
        'mysqldump',
        '--single-transaction',
        '--routines',
        '--triggers',
        '-h', host,
        '-P', port,
        '-u', database.database_user,
        database.database_name,
    ]
    env = os.environ.copy()
    env['MYSQL_PWD'] = password
    result = run_command(
        cmd,
        display_command=['mysqldump', '--single-transaction', '--routines', '--triggers', '-h', host, '-P', port, '-u', database.database_user, database.database_name],
        timeout=120,
        env=env,
        text=False,
    )
    if result.returncode != 0:
        raise BackupProvisioningError(result.stderr_text or result.stdout_text or 'mysqldump failed.')

    with gzip.open(destination, 'wb') as gz:
        gz.write(result.stdout if isinstance(result.stdout, bytes) else result.stdout.encode())
    return f'Dumped MariaDB database {database.database_name} with mysqldump. Password was not stored in the task log.'


def _finalize_file(path: Path, output: str) -> BackupExecutionResult:
    if not path.exists() or not path.is_file():
        raise BackupProvisioningError('Backup command completed but the expected backup file was not created.')
    return BackupExecutionResult(
        file_path=str(path),
        file_size=path.stat().st_size,
        checksum=_sha256(path),
        output=output,
    )


def run_files_backup(backup: BackupJob) -> BackupExecutionResult:
    target_dir = _backup_root() / _safe_target_name(backup)
    destination = target_dir / f'files-{_timestamp()}.tar.gz'
    output = _site_archive(backup, destination)
    return _finalize_file(destination, output)


def run_database_backup(backup: BackupJob) -> BackupExecutionResult:
    target_dir = _backup_root() / _safe_target_name(backup)
    destination = target_dir / f'database-{_timestamp()}.sql.gz'
    output = _database_dump(backup, destination)
    return _finalize_file(destination, output)


def run_full_backup(backup: BackupJob) -> BackupExecutionResult:
    target_dir = _backup_root() / _safe_target_name(backup)
    destination = target_dir / f'full-{_timestamp()}.tar.gz'
    target_dir.mkdir(parents=True, exist_ok=True)

    outputs = []
    with tempfile.TemporaryDirectory(prefix='plazapanel-full-backup-') as tmp:
        tmp_path = Path(tmp)
        components = []
        if backup.website:
            files_component = tmp_path / 'website-files.tar.gz'
            outputs.append(_site_archive(backup, files_component))
            components.append((files_component, 'website-files.tar.gz'))
        if backup.database:
            db_component = tmp_path / 'database.sql.gz'
            outputs.append(_database_dump(backup, db_component))
            components.append((db_component, 'database.sql.gz'))
        if not components:
            raise BackupProvisioningError('A full backup needs at least a website or a database.')
        with tarfile.open(destination, 'w:gz') as tar:
            for component, arcname in components:
                tar.add(component, arcname=arcname)
    return _finalize_file(destination, ' '.join(outputs) + f' Created full backup bundle with {len(components)} component(s).')


def execute_backup_job(backup: BackupJob, *, created_by=None) -> ServerTask:
    backup.full_clean()
    task = _create_task(backup, created_by=created_by)
    task.mark_running()
    _mark_backup_running(backup)

    try:
        require_backup_provisioning_enabled()
        if backup.backup_type == BackupJob.BackupType.FILES:
            result = run_files_backup(backup)
        elif backup.backup_type == BackupJob.BackupType.DATABASE:
            result = run_database_backup(backup)
        elif backup.backup_type == BackupJob.BackupType.FULL:
            result = run_full_backup(backup)
        else:
            raise BackupProvisioningError(f'Unsupported backup type: {backup.backup_type}')

        _update_backup_success(backup, result)
        task.command = f'backup:run backup_id={backup.pk} type={backup.backup_type} target={backup.target_label} output={result.file_path}'
        task.mark_success(output=f'{result.output}\nFile: {result.file_path}\nSize: {result.file_size} bytes\nSHA256: {result.checksum}')
        return task
    except Exception as exc:
        _update_backup_failed(backup)
        task.mark_failed(error=str(exc))
        raise


# -----------------------------
# Backup restore / rollback
# -----------------------------

@dataclass
class BackupRestoreResult:
    output: str
    safety_backup_paths: list[str]


def _safe_tar_members(tar: tarfile.TarFile, *, expected_prefix: str | None = None):
    """Validate tar members before extraction.

    Backup archives generated by PlazaPanel should contain either a public_html/
    directory, website-files.tar.gz, or database.sql.gz.  We still validate every
    restore archive to prevent absolute paths or path traversal.
    """
    members = tar.getmembers()
    for member in members:
        name = member.name.replace('\\', '/')
        if name.startswith('/') or name.startswith('../') or '/../' in name:
            raise BackupProvisioningError(f'Unsafe path in backup archive: {member.name}')
        if expected_prefix and not (name == expected_prefix.rstrip('/') or name.startswith(expected_prefix.rstrip('/') + '/')):
            raise BackupProvisioningError(f'Unexpected file in backup archive: {member.name}. Expected {expected_prefix}/ contents.')
        if member.isdev() or member.issym() or member.islnk():
            raise BackupProvisioningError(f'Unsafe special file in backup archive: {member.name}')
    return members


def _clear_directory_contents(path: Path):
    path.mkdir(parents=True, exist_ok=True)
    for item in path.iterdir():
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item)
        else:
            item.unlink()


def _restore_public_html_tar(archive_path: Path, document_root: Path) -> str:
    _ensure_under(document_root, _web_root(), 'Website document root')
    document_root.parent.mkdir(parents=True, exist_ok=True)

    with tarfile.open(archive_path, 'r:gz') as tar:
        members = _safe_tar_members(tar, expected_prefix='public_html')
        with tempfile.TemporaryDirectory(prefix='plazapanel-restore-files-') as tmp:
            tmp_path = Path(tmp)
            tar.extractall(tmp_path, members=members)
            extracted_public = tmp_path / 'public_html'

            if not extracted_public.exists() or not extracted_public.is_dir():
                raise BackupProvisioningError('Backup archive does not contain a public_html directory.')

            # Only clear the live document root after the archive has been
            # validated and staged successfully.
            _clear_directory_contents(document_root)

            for item in extracted_public.iterdir():
                target = document_root / item.name
                shutil.move(str(item), str(target))

    return f'Restored website files into {document_root}.'


def _restore_database_dump(database, dump_path: Path) -> str:
    password = database.get_password()
    if not password:
        raise BackupProvisioningError('This database record has no stored password. Reset the database password first.')

    host = database.database_host or getattr(settings, 'PLAZAPANEL_MARIADB_HOST', 'localhost')
    port = str(getattr(settings, 'PLAZAPANEL_MARIADB_PORT', '3306'))
    if dump_path.suffix == '.gz':
        with gzip.open(dump_path, 'rb') as handle:
            sql_bytes = handle.read()
    else:
        sql_bytes = dump_path.read_bytes()

    cmd = ['mysql', '-h', host, '-P', port, '-u', database.database_user, database.database_name]
    env = os.environ.copy()
    env['MYSQL_PWD'] = password
    result = run_command(
        cmd,
        display_command=['mysql', '-h', host, '-P', port, '-u', database.database_user, database.database_name],
        timeout=180,
        env=env,
        text=False,
        input_data=sql_bytes,
    )
    if result.returncode != 0:
        raise BackupProvisioningError(result.stderr_text or result.stdout_text or 'mysql restore failed.')
    return f'Restored MariaDB dump into {database.database_name}. Password was not stored in the task log.'


def _extract_full_backup_components(full_archive: Path) -> tuple[tempfile.TemporaryDirectory, Path | None, Path | None]:
    tmp = tempfile.TemporaryDirectory(prefix='plazapanel-full-restore-')
    tmp_path = Path(tmp.name)
    with tarfile.open(full_archive, 'r:gz') as tar:
        members = _safe_tar_members(tar)
        allowed = {'website-files.tar.gz', 'database.sql.gz'}
        for member in members:
            if member.name not in allowed:
                raise BackupProvisioningError(f'Unexpected component in full backup: {member.name}')
        tar.extractall(tmp_path, members=members)
    files_component = tmp_path / 'website-files.tar.gz'
    db_component = tmp_path / 'database.sql.gz'
    return tmp, files_component if files_component.exists() else None, db_component if db_component.exists() else None


def _create_safety_backup_for_restore(backup: BackupJob) -> list[str]:
    paths = []
    target_dir = _backup_root() / _safe_target_name(backup)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = _timestamp()
    if backup.website and backup.website.document_root:
        path = target_dir / f'pre-restore-files-{stamp}.tar.gz'
        _site_archive(backup, path)
        paths.append(str(path))
    if backup.database:
        path = target_dir / f'pre-restore-database-{stamp}.sql.gz'
        _database_dump(backup, path)
        paths.append(str(path))
    return paths


def restore_backup_job(backup: BackupJob, *, created_by=None, create_safety_backup: bool = True) -> ServerTask:
    task = create_task(
        title=f'Restore {backup.get_backup_type_display()} backup #{backup.pk}',
        task_type=ServerTask.TaskType.RESTORE_BACKUP,
        command=f'backup:restore backup_id={backup.pk} type={backup.backup_type} target={backup.target_label}',
        created_by=created_by,
        status=ServerTask.Status.PENDING,
    )
    task.mark_running()

    try:
        require_backup_provisioning_enabled()
        if backup.status not in {BackupJob.Status.SUCCESS, BackupJob.Status.RESTORED}:
            raise BackupProvisioningError('Only successful or previously restored backups can be restored.')
        if not backup.file_path:
            raise BackupProvisioningError('This backup has no file path to restore from.')

        backup_root = _backup_root()
        source = _ensure_under(Path(backup.file_path), backup_root, 'Backup source file')
        if not source.exists() or not source.is_file():
            raise BackupProvisioningError(f'Backup file no longer exists: {source}')

        safety_paths = _create_safety_backup_for_restore(backup) if create_safety_backup else []
        outputs = []
        if safety_paths:
            outputs.append('Created pre-restore safety backup(s): ' + ', '.join(safety_paths))

        if backup.backup_type == BackupJob.BackupType.FILES:
            if not backup.website:
                raise BackupProvisioningError('A website is required to restore website files.')
            outputs.append(_restore_public_html_tar(source, Path(backup.website.document_root).resolve()))
        elif backup.backup_type == BackupJob.BackupType.DATABASE:
            if not backup.database:
                raise BackupProvisioningError('A database is required to restore a database backup.')
            outputs.append(_restore_database_dump(backup.database, source))
        elif backup.backup_type == BackupJob.BackupType.FULL:
            tmp, files_component, db_component = _extract_full_backup_components(source)
            try:
                if files_component:
                    if not backup.website:
                        raise BackupProvisioningError('Full backup contains website files, but this backup record has no website.')
                    outputs.append(_restore_public_html_tar(files_component, Path(backup.website.document_root).resolve()))
                if db_component:
                    if not backup.database:
                        raise BackupProvisioningError('Full backup contains a database dump, but this backup record has no database.')
                    outputs.append(_restore_database_dump(backup.database, db_component))
            finally:
                tmp.cleanup()
        else:
            raise BackupProvisioningError(f'Unsupported backup type: {backup.backup_type}')

        backup.status = BackupJob.Status.RESTORED
        backup.completed_at = timezone.now()
        backup.save(update_fields=['status', 'completed_at', 'updated_at'])
        task.mark_success(output='\n'.join(outputs) + '\nRestore completed successfully.')
        return task
    except Exception as exc:
        task.mark_failed(error=str(exc))
        raise
