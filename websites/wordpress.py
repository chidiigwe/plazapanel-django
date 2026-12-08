"""Managed WordPress installer for PlazaPanel Phase 24.

The first WordPress installer is intentionally admin-first.  It prepares a
WordPress codebase and wp-config.php for an already provisioned PlazaPanel
website.  The browser-based WordPress installer is then used to create the
WordPress admin account.
"""

from __future__ import annotations

import os
import pwd
import grp
import secrets
import shutil
import tarfile
import urllib.request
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

WORDPRESS_DOWNLOAD_URL = getattr(settings, 'PLAZAPANEL_WORDPRESS_DOWNLOAD_URL', 'https://wordpress.org/latest.tar.gz')
WORDPRESS_INSTALL_TIMEOUT = int(getattr(settings, 'PLAZAPANEL_WORDPRESS_INSTALL_TIMEOUT', 90))


class WordPressInstallError(RuntimeError):
    """Raised when WordPress cannot be installed safely."""


@dataclass
class WordPressInstallReport:
    ok: bool
    output: str = ''
    error: str = ''
    install_url: str = ''


def wordpress_installation_enabled() -> bool:
    return provisioning_enabled() and bool(getattr(settings, 'PLAZAPANEL_WORDPRESS_INSTALL_ENABLED', True))


def require_wordpress_installation_enabled():
    if not wordpress_installation_enabled():
        raise ProvisioningDisabled(
            'WordPress installation is disabled. Enable PLAZAPANEL_PROVISIONING_ENABLED=True '
            'inside a safe container/VPS before installing managed applications.'
        )


ALLOWED_WORDPRESS_DOTFILES = {'.htaccess'}
BLOCKED_WORDPRESS_HIDDEN_NAMES = {
    '.env',
    '.env.local',
    '.env.production',
    '.env.development',
    '.git',
    '.github',
    '.gitignore',
    '.ssh',
    '.aws',
    '.htpasswd',
}


def apply_wordpress_permissions(public_html: Path) -> list[str]:
    """Apply WordPress-safe ownership and permissions.

    In the current PlazaPanel stack, PHP-FPM runs as www-data.  WordPress must
    be readable by PHP-FPM, while wp-config.php should remain less permissive
    than normal public files.
    """
    output: list[str] = []
    public_html = public_html.resolve()
    try:
        uid = pwd.getpwnam('www-data').pw_uid
        gid = grp.getgrnam('www-data').gr_gid
    except KeyError:
        uid = gid = None
        output.append('www-data user/group was not found; ownership was not changed.')

    for root, dirs, files in os.walk(public_html):
        root_path = Path(root)
        if uid is not None and gid is not None:
            try:
                os.chown(root_path, uid, gid)
            except OSError:
                pass
        try:
            root_path.chmod(0o755)
        except OSError:
            pass
        for directory in dirs:
            path = root_path / directory
            if uid is not None and gid is not None:
                try:
                    os.chown(path, uid, gid)
                except OSError:
                    pass
            try:
                path.chmod(0o755)
            except OSError:
                pass
        for filename in files:
            path = root_path / filename
            if uid is not None and gid is not None:
                try:
                    os.chown(path, uid, gid)
                except OSError:
                    pass
            try:
                path.chmod(0o644)
            except OSError:
                pass

    wp_config = public_html / 'wp-config.php'
    if wp_config.exists():
        if uid is not None and gid is not None:
            try:
                os.chown(wp_config, uid, gid)
            except OSError:
                pass
        try:
            wp_config.chmod(0o640)
        except OSError:
            pass
        output.append(f'Set wp-config.php permissions to 640 at {wp_config}.')
    output.append(f'Applied WordPress-safe ownership/permissions under {public_html}.')
    return output


def _is_safe_tar_member(name: str) -> PurePosixPath | None:
    cleaned = (name or '').replace('\\', '/').strip('/')
    if not cleaned:
        return None
    rel = PurePosixPath(cleaned)
    if rel.is_absolute():
        raise WordPressInstallError(f'Unsafe archive path: {name}')
    parts = [part for part in rel.parts if part not in {'', '.'}]
    if not parts or any(part == '..' for part in parts):
        raise WordPressInstallError(f'Unsafe archive path: {name}')
    # The official package is rooted at wordpress/.  Strip that folder.
    if parts[0] == 'wordpress':
        parts = parts[1:]
    if not parts:
        return None

    for part in parts:
        if not part.startswith('.'):
            continue
        lowered = part.lower()
        if lowered in ALLOWED_WORDPRESS_DOTFILES:
            continue
        if lowered in BLOCKED_WORDPRESS_HIDDEN_NAMES or lowered.startswith('.env'):
            raise WordPressInstallError(f'Dangerous hidden file/folder is blocked in WordPress package: {name}')
        raise WordPressInstallError(f'Hidden file/folder is blocked in WordPress package: {name}')
    return PurePosixPath(*parts)


def _safe_under(path: Path, root: Path) -> Path:
    try:
        return safe_path_under(path, root, label='WordPress install path')
    except SafetyError as exc:
        raise WordPressInstallError(str(exc)) from exc


def _clear_public_html(root: Path) -> int:
    removed = 0
    for child in root.iterdir():
        if child.name.startswith('.'):
            continue
        target = _safe_under(child, root)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        removed += 1
    return removed


def _download_wordpress(target_archive: Path) -> None:
    request = urllib.request.Request(WORDPRESS_DOWNLOAD_URL, headers={'User-Agent': 'PlazaPanel/0.1 WordPress Installer'})
    with urllib.request.urlopen(request, timeout=WORDPRESS_INSTALL_TIMEOUT) as response:
        with target_archive.open('wb') as handle:
            shutil.copyfileobj(response, handle)


def _extract_wordpress(archive_path: Path, destination_root: Path) -> int:
    extracted = 0
    try:
        with tarfile.open(archive_path, 'r:gz') as archive:
            for member in archive.getmembers():
                rel = _is_safe_tar_member(member.name)
                if rel is None:
                    continue
                target = _safe_under(destination_root / Path(*rel.parts), destination_root)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    continue
                with source, target.open('wb') as out:
                    shutil.copyfileobj(source, out)
                try:
                    target.chmod(0o644)
                except OSError:
                    pass
                extracted += 1
    except tarfile.TarError as exc:
        raise WordPressInstallError(f'WordPress archive could not be extracted: {exc}') from exc
    return extracted


def _wp_salt() -> str:
    return secrets.token_urlsafe(48)


def _validate_table_prefix(prefix: str) -> str:
    prefix = (prefix or 'wp_').strip()
    if not prefix:
        prefix = 'wp_'
    allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
    if any(ch not in allowed for ch in prefix):
        raise WordPressInstallError('WordPress table prefix may contain only letters, numbers, and underscores.')
    if not prefix.endswith('_'):
        prefix += '_'
    if len(prefix) > 30:
        raise WordPressInstallError('WordPress table prefix is too long. Use 30 characters or fewer.')
    return prefix


def write_wp_config(*, website: Website, database, table_prefix: str = 'wp_') -> Path:
    root = get_site_root(website)
    db_password = database.get_password()
    if not db_password:
        raise WordPressInstallError('Selected database has no stored password. Reset or regenerate the database password first.')
    table_prefix = _validate_table_prefix(table_prefix)
    config_path = _safe_under(root / 'wp-config.php', root)
    content = f"""<?php
/**
 * WordPress configuration generated by PlazaPanel.
 * Keep this file private.
 */
define( 'DB_NAME', '{database.database_name}' );
define( 'DB_USER', '{database.database_user}' );
define( 'DB_PASSWORD', '{db_password.replace("'", "\\'")}' );
define( 'DB_HOST', '{database.database_host or 'localhost'}' );
define( 'DB_CHARSET', 'utf8mb4' );
define( 'DB_COLLATE', '' );

define( 'AUTH_KEY',         '{_wp_salt()}' );
define( 'SECURE_AUTH_KEY',  '{_wp_salt()}' );
define( 'LOGGED_IN_KEY',    '{_wp_salt()}' );
define( 'NONCE_KEY',        '{_wp_salt()}' );
define( 'AUTH_SALT',        '{_wp_salt()}' );
define( 'SECURE_AUTH_SALT', '{_wp_salt()}' );
define( 'LOGGED_IN_SALT',   '{_wp_salt()}' );
define( 'NONCE_SALT',       '{_wp_salt()}' );

$table_prefix = '{table_prefix}';

define( 'WP_DEBUG', false );

if ( ! defined( 'ABSPATH' ) ) {{
    define( 'ABSPATH', __DIR__ . '/' );
}}

require_once ABSPATH . 'wp-settings.php';
"""
    config_path.write_text(content, encoding='utf-8')
    try:
        config_path.chmod(0o640)
    except OSError:
        pass
    return config_path


def install_wordpress(*, website: Website, database, replace_existing: bool = False, backup_before_install: bool = True, table_prefix: str = 'wp_', created_by=None) -> ServerTask:
    """Install WordPress files and wp-config.php into a provisioned website."""
    task = create_task(
        title=f'Install WordPress for {website.domain}',
        task_type=ServerTask.TaskType.OTHER,
        command=f'phase24:install_wordpress domain={website.domain} database={database.database_name} user={database.database_user}',
        created_by=created_by,
        status=ServerTask.Status.PENDING,
    )
    task.mark_running()
    output: list[str] = []
    try:
        require_wordpress_installation_enabled()
        if not website.is_provisioned:
            raise WordPressInstallError('Provision the website on the server before installing WordPress.')
        if not website.php_enabled:
            raise WordPressInstallError('WordPress requires a PHP website/runtime. Edit the website and set it to PHP/WordPress first.')
        if not database or database.website_id != website.id:
            raise WordPressInstallError('Select a database assigned to this website.')
        if not database.is_provisioned:
            raise WordPressInstallError('Provision the selected database in MariaDB before installing WordPress.')
        root = get_site_root(website)
        if not root.exists():
            raise WordPressInstallError('The website document root does not exist. Provision the website first.')

        if backup_before_install:
            # Reuse the backup subsystem when possible.  It records its own task too.
            try:
                backup_job = None
                from backups.models import BackupJob
                backup_job = BackupJob.objects.create(
                    website=website,
                    backup_type=BackupJob.BackupType.FILES,
                    status=BackupJob.Status.PENDING,
                    created_by=created_by,
                )
                execute_backup_job(backup_job, created_by=created_by)
                output.append(f'Pre-install backup created: {backup_job.file_path}')
            except Exception as backup_exc:
                raise WordPressInstallError(f'Pre-install backup failed: {backup_exc}') from backup_exc

        if replace_existing:
            removed = _clear_public_html(root)
            output.append(f'Removed {removed} existing top-level item(s) from public_html.')

        with TemporaryDirectory() as tmp:
            archive_path = Path(tmp) / 'wordpress-latest.tar.gz'
            _download_wordpress(archive_path)
            output.append(f'Downloaded WordPress from {WORDPRESS_DOWNLOAD_URL}.')
            extracted = _extract_wordpress(archive_path, root)
            output.append(f'Extracted {extracted} WordPress file(s).')

        config_path = write_wp_config(website=website, database=database, table_prefix=table_prefix)
        output.append(f'Generated wp-config.php at {config_path}.')
        output.extend(apply_wordpress_permissions(root))

        update_fields = []
        if hasattr(Website, 'ClientSiteCategory') and website.client_site_category != Website.ClientSiteCategory.WORDPRESS:
            website.client_site_category = Website.ClientSiteCategory.WORDPRESS
            update_fields.append('client_site_category')
        if hasattr(Website, 'Runtime') and website.runtime != Website.Runtime.PHP:
            website.runtime = Website.Runtime.PHP
            update_fields.append('runtime')
        if hasattr(Website, 'AppTemplate') and website.app_template != Website.AppTemplate.WORDPRESS:
            website.app_template = Website.AppTemplate.WORDPRESS
            update_fields.append('app_template')
        if not website.php_enabled:
            website.php_enabled = True
            update_fields.append('php_enabled')
        if getattr(website, 'site_type', None) != Website.SiteType.PHP:
            website.site_type = Website.SiteType.PHP
            update_fields.append('site_type')
        if update_fields:
            update_fields.append('updated_at')
            website.save(update_fields=update_fields)
            output.append('Updated website record to WordPress/PHP managed hosting profile.')

        install_url = f'http://{website.domain}/wp-admin/install.php'
        output.append(f'Complete setup in browser: {install_url}')
        task.mark_success(output='\n'.join(output))
        return task
    except Exception as exc:
        task.mark_failed(error=str(exc), output='\n'.join(output))
        raise
