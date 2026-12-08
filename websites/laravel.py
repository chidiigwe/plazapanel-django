"""Managed Laravel / Composer app installer for PlazaPanel Phase 25."""

from __future__ import annotations

import base64
import os
import pwd
import grp
import secrets
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from django.conf import settings
from django.utils import timezone

from backups.provisioning import execute_backup_job
from server.command_runner import ProvisioningDisabled, provisioning_enabled
from server.safety import SafetyError, safe_path_under
from tasklog.models import ServerTask
from tasklog.services import create_task

from .file_manager import get_site_root
from .models import Website
from .provisioning import regenerate_nginx_config

MAX_LARAVEL_ZIP_SIZE = 150 * 1024 * 1024
MAX_LARAVEL_FILES = 12000
BLOCKED_LARAVEL_NAMES = {'.git', '.github', '.ssh', '.aws', '.htpasswd'}
BLOCKED_LARAVEL_EXTENSIONS = {'.sh', '.bash', '.zsh', '.exe', '.bin', '.so', '.service', '.socket', '.timer'}
ALLOWED_LARAVEL_DOTFILES = {'.env.example', '.editorconfig', '.gitattributes', '.gitignore'}


class LaravelInstallError(RuntimeError):
    """Raised when a Laravel/Composer application cannot be installed safely."""


@dataclass
class LaravelInstallReport:
    ok: bool
    output: str = ''
    error: str = ''
    app_url: str = ''


def laravel_installation_enabled() -> bool:
    return provisioning_enabled() and bool(getattr(settings, 'PLAZAPANEL_LARAVEL_INSTALL_ENABLED', True))


def require_laravel_installation_enabled():
    if not laravel_installation_enabled():
        raise ProvisioningDisabled(
            'Laravel/Composer installation is disabled. Enable PLAZAPANEL_PROVISIONING_ENABLED=True '
            'inside a safe container/VPS before installing managed applications.'
        )


def _website_base_dir(website: Website) -> Path:
    web_root = Path(getattr(settings, 'PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel')).resolve()
    base = (web_root / website.domain).resolve()
    try:
        return safe_path_under(base, web_root, label='Laravel website base')
    except SafetyError as exc:
        raise LaravelInstallError(str(exc)) from exc


def get_laravel_project_root(website: Website) -> Path:
    return _website_base_dir(website) / 'app'


def get_laravel_public_root(website: Website) -> Path:
    return get_laravel_project_root(website) / 'public'


def _safe_under(path: Path, root: Path) -> Path:
    try:
        return safe_path_under(path, root, label='Laravel install path')
    except SafetyError as exc:
        raise LaravelInstallError(str(exc)) from exc


def _safe_zip_member_name(name: str) -> PurePosixPath | None:
    cleaned = (name or '').replace('\\', '/').strip('/')
    if not cleaned:
        return None
    rel = PurePosixPath(cleaned)
    if rel.is_absolute():
        raise LaravelInstallError(f'Unsafe ZIP path: {name}')
    parts = [part for part in rel.parts if part not in {'', '.'}]
    if not parts or any(part == '..' for part in parts):
        raise LaravelInstallError(f'Unsafe ZIP path: {name}')

    # Common GitHub ZIPs contain one root folder. Later we strip it if it is clearly a wrapper.
    for part in parts:
        if not part.startswith('.'):
            continue
        lowered = part.lower()
        if lowered in ALLOWED_LARAVEL_DOTFILES:
            continue
        if lowered in BLOCKED_LARAVEL_NAMES or lowered.startswith('.env'):
            raise LaravelInstallError(f'Dangerous hidden file/folder is blocked in Laravel package: {name}')
        raise LaravelInstallError(f'Hidden file/folder is blocked in Laravel package: {name}')
    suffix = Path(parts[-1]).suffix.lower()
    if suffix in BLOCKED_LARAVEL_EXTENSIONS:
        raise LaravelInstallError(f'Files ending in {suffix} are blocked in Laravel packages.')
    return PurePosixPath(*parts)


def _detect_wrapper_prefix(members: list[PurePosixPath]) -> str | None:
    first_parts = {m.parts[0] for m in members if len(m.parts) > 1}
    if len(first_parts) != 1:
        return None
    prefix = next(iter(first_parts))
    important = {'artisan', 'composer.json', 'public'}
    for m in members:
        parts = m.parts
        if len(parts) >= 2 and parts[0] == prefix and parts[1] in important:
            return prefix
    return None


def _clear_project_root(project_root: Path) -> int:
    removed = 0
    if not project_root.exists():
        return removed
    for child in project_root.iterdir():
        if child.name.startswith('.'):
            continue
        target = _safe_under(child, project_root)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        removed += 1
    return removed


def _extract_laravel_zip(uploaded_file, project_root: Path) -> int:
    if uploaded_file.size > MAX_LARAVEL_ZIP_SIZE:
        raise LaravelInstallError('The Laravel ZIP is too large for the Phase 25 limit of 150 MB.')
    if not uploaded_file.name.lower().endswith('.zip'):
        raise LaravelInstallError('Only .zip Laravel/Composer application packages are supported in Phase 25.')

    extracted = 0
    with TemporaryDirectory() as tmp_dir:
        tmp_zip = Path(tmp_dir) / 'laravel.zip'
        with tmp_zip.open('wb') as handle:
            for chunk in uploaded_file.chunks():
                handle.write(chunk)
        if not zipfile.is_zipfile(tmp_zip):
            raise LaravelInstallError('The uploaded file is not a valid ZIP archive.')

        with zipfile.ZipFile(tmp_zip) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_LARAVEL_FILES:
                raise LaravelInstallError(f'The Laravel package contains too many files. Limit: {MAX_LARAVEL_FILES}.')
            safe: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
            safe_paths: list[PurePosixPath] = []
            for info in infos:
                rel = _safe_zip_member_name(info.filename)
                if rel is None:
                    continue
                safe.append((info, rel))
                safe_paths.append(rel)
            if not safe:
                raise LaravelInstallError('The ZIP package does not contain deployable Laravel files.')

            wrapper = _detect_wrapper_prefix(safe_paths)
            for info, rel in safe:
                parts = rel.parts
                if wrapper and parts and parts[0] == wrapper:
                    parts = parts[1:]
                if not parts:
                    continue
                destination = _safe_under(project_root / Path(*parts), project_root)
                if info.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info, 'r') as src, destination.open('wb') as dst:
                    shutil.copyfileobj(src, dst)
                try:
                    destination.chmod(0o644)
                except OSError:
                    pass
                extracted += 1
    return extracted


def _app_key() -> str:
    return 'base64:' + base64.b64encode(secrets.token_bytes(32)).decode('ascii')


def _escape_env(value: str) -> str:
    value = str(value or '')
    if value == '' or any(ch.isspace() for ch in value) or any(ch in value for ch in ['#', '"', "'", '=']):
        return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'
    return value


def write_laravel_env(*, website: Website, database=None, app_name: str = '', app_env: str = 'production', app_debug: bool = False) -> Path:
    project_root = get_laravel_project_root(website)
    env_path = _safe_under(project_root / '.env', project_root)
    app_url = f'http://{website.domain}'
    lines = [
        f'APP_NAME={_escape_env(app_name or website.domain)}',
        f'APP_ENV={app_env or "production"}',
        f'APP_KEY={_app_key()}',
        f'APP_DEBUG={"true" if app_debug else "false"}',
        f'APP_URL={app_url}',
        '',
        'LOG_CHANNEL=stack',
        'LOG_LEVEL=error',
        '',
    ]
    if database is not None:
        password = database.get_password()
        if not password:
            raise LaravelInstallError('Selected database has no stored password. Reset/regenerate the database password first.')
        lines.extend([
            'DB_CONNECTION=mysql',
            f'DB_HOST={database.database_host or "localhost"}',
            'DB_PORT=3306',
            f'DB_DATABASE={database.database_name}',
            f'DB_USERNAME={database.database_user}',
            f'DB_PASSWORD={_escape_env(password)}',
        ])
    else:
        lines.extend(['DB_CONNECTION=sqlite', '# DB_DATABASE=/absolute/path/database.sqlite'])
    env_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    try:
        env_path.chmod(0o640)
    except OSError:
        pass
    return env_path


def apply_laravel_permissions(project_root: Path) -> list[str]:
    output: list[str] = []
    try:
        uid = pwd.getpwnam('www-data').pw_uid
        gid = grp.getgrnam('www-data').gr_gid
    except KeyError:
        uid = gid = None
        output.append('www-data user/group was not found; ownership was not changed.')
    for root, dirs, files in os.walk(project_root):
        root_path = Path(root)
        if uid is not None and gid is not None:
            try: os.chown(root_path, uid, gid)
            except OSError: pass
        try: root_path.chmod(0o755)
        except OSError: pass
        for directory in dirs:
            path = root_path / directory
            if uid is not None and gid is not None:
                try: os.chown(path, uid, gid)
                except OSError: pass
            try: path.chmod(0o755)
            except OSError: pass
        for filename in files:
            path = root_path / filename
            if uid is not None and gid is not None:
                try: os.chown(path, uid, gid)
                except OSError: pass
            try: path.chmod(0o644)
            except OSError: pass
    for rel in ['storage', 'bootstrap/cache']:
        path = project_root / rel
        if path.exists():
            for root, dirs, files in os.walk(path):
                root_path = Path(root)
                try: root_path.chmod(0o775)
                except OSError: pass
                for directory in dirs:
                    try: (root_path / directory).chmod(0o775)
                    except OSError: pass
                for filename in files:
                    try: (root_path / filename).chmod(0o664)
                    except OSError: pass
            output.append(f'Set writable permissions for {path}.')
    env_path = project_root / '.env'
    if env_path.exists():
        try: env_path.chmod(0o640)
        except OSError: pass
    output.append(f'Applied Laravel-safe permissions under {project_root}.')
    return output


def _run_command(args: list[str], *, cwd: Path, timeout: int = 180) -> str:
    try:
        completed = subprocess.run(args, cwd=str(cwd), check=False, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise LaravelInstallError(f'{args[0]} was not found. Install it before running this action.') from exc
    except subprocess.TimeoutExpired as exc:
        raise LaravelInstallError(f'Command timed out: {" ".join(args)}') from exc
    output = (completed.stdout or '') + (('\n' + completed.stderr) if completed.stderr else '')
    if completed.returncode != 0:
        raise LaravelInstallError(f'Command failed: {" ".join(args)}\n{output[-4000:]}')
    return output.strip()




def _action_succeeded(result) -> bool:
    """
    Support both command/report objects with .ok and ServerTask objects with .status.
    Phase 30.1 hotfix: execute_backup_job returns ServerTask, not a report object.
    """
    if getattr(result, "ok", None) is not None:
        return bool(result.ok)
    return getattr(result, "status", None) == ServerTask.Status.SUCCESS


def _action_error(result) -> str:
    """Safely extract an error message from reports, command results, or ServerTask objects."""
    return (
        getattr(result, "error", "")
        or getattr(result, "stderr", "")
        or getattr(result, "output", "")
        or "Unknown error"
    )


def install_laravel_app(*, website: Website, package_file, database=None, replace_existing: bool = False, backup_before_install: bool = True, run_composer: bool = True, run_migrations: bool = False, app_name: str = '', app_env: str = 'production', app_debug: bool = False, created_by=None) -> ServerTask:
    require_laravel_installation_enabled()
    if not website.is_provisioned:
        raise LaravelInstallError('Provision the website before installing a Laravel/Composer app.')
    if not website.php_enabled:
        raise LaravelInstallError('Laravel requires a PHP-enabled website. Set the runtime/template to PHP/Laravel first.')
    if database is not None and not database.is_provisioned:
        raise LaravelInstallError('Selected database must be provisioned before Laravel installation.')

    command = f'phase25:install_laravel domain={website.domain} database={getattr(database, "database_name", "none")} composer={run_composer} migrate={run_migrations}'
    task = create_task(title=f'Install Laravel/Composer app for {website.domain}', task_type=ServerTask.TaskType.OTHER, command=command, created_by=created_by, status=ServerTask.Status.RUNNING)
    task.mark_running()
    output: list[str] = []

    try:
        old_root = get_site_root(website)
        base_dir = _website_base_dir(website)
        project_root = get_laravel_project_root(website)
        public_root = get_laravel_public_root(website)
        base_dir.mkdir(parents=True, exist_ok=True)

        if backup_before_install and old_root.exists():
            from backups.models import BackupJob
            backup = BackupJob.objects.create(website=website, backup_type=BackupJob.BackupType.FILES, status=BackupJob.Status.PENDING, created_by=created_by)
            report = execute_backup_job(backup)
            if _action_succeeded(report):
                output.append(f'Pre-install backup created: {backup.file_path}')
            else:
                output.append(f'Pre-install backup failed but installation continued: {_action_error(report)}')

        if replace_existing:
            removed = _clear_project_root(project_root)
            output.append(f'Removed {removed} existing top-level item(s) from Laravel app directory.')
        project_root.mkdir(parents=True, exist_ok=True)

        extracted = _extract_laravel_zip(package_file, project_root)
        output.append(f'Extracted {extracted} Laravel/Composer file(s) into {project_root}.')

        if not (project_root / 'composer.json').exists():
            raise LaravelInstallError('composer.json was not found at the extracted project root. Upload a Laravel/Composer project ZIP.')
        if not public_root.exists() or not (public_root / 'index.php').exists():
            raise LaravelInstallError('public/index.php was not found. Laravel/Composer web root must contain public/index.php.')

        env_path = write_laravel_env(website=website, database=database, app_name=app_name, app_env=app_env, app_debug=app_debug)
        output.append(f'Generated Laravel .env at {env_path}.')

        if run_composer:
            composer_output = _run_command(['composer', 'install', '--no-dev', '--optimize-autoloader', '--no-interaction'], cwd=project_root, timeout=600)
            output.append('Ran composer install --no-dev --optimize-autoloader.')
            if composer_output:
                output.append(composer_output[-3000:])

        if run_migrations:
            migrate_output = _run_command(['php', 'artisan', 'migrate', '--force', '--no-interaction'], cwd=project_root, timeout=300)
            output.append('Ran php artisan migrate --force.')
            if migrate_output:
                output.append(migrate_output[-3000:])

        output.extend(apply_laravel_permissions(project_root))

        website.document_root = str(public_root)
        website.runtime = Website.Runtime.PHP
        website.app_template = Website.AppTemplate.LARAVEL
        website.client_site_category = Website.ClientSiteCategory.CUSTOM_APP
        website.site_type = Website.SiteType.PHP
        website.php_enabled = True
        website.managed_by_team = True
        website.save()
        output.append('Updated website record to Laravel/PHP managed hosting profile.')

        nginx_report = regenerate_nginx_config(website)
        if _action_succeeded(nginx_report):
            output.append('Regenerated Nginx config for Laravel public/ web root.')
        else:
            output.append(f'Nginx regeneration failed: {_action_error(nginx_report)}')

        output.append(f'Laravel app URL: http://{website.domain}')
        task.mark_success(output='\n'.join(output))
        return task
    except Exception as exc:
        task.mark_failed(output='\n'.join(output), error=str(exc))
        if isinstance(exc, LaravelInstallError):
            raise
        raise LaravelInstallError(str(exc)) from exc
