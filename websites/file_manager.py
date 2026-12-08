"""Website file-manager helpers for PlazaPanel Phase 19.

This module intentionally keeps file operations small and conservative. All file
paths are resolved under the website's document_root and then checked again
against PLAZAPANEL_WEB_ROOT so a request can never escape the managed website
area.
"""

from __future__ import annotations

import mimetypes
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterable

from django.conf import settings
from django.utils import timezone

from server.safety import SafetyError, safe_path_under
from websites.file_manager_access import resolve_file_manager_root, ensure_path_within_root, assert_can_modify_path, user_is_staff_admin


EDITABLE_EXTENSIONS = {'.html', '.htm', '.css', '.js', '.txt', '.md', '.json', '.xml', '.php', '.ini', '.conf'}
BLOCKED_EXTENSIONS = {'.py', '.sh', '.bash', '.zsh', '.pl', '.cgi', '.exe', '.bin', '.so', '.service'}
MAX_UPLOAD_SIZE = 10 * 1024 * 1024  # 10 MB for the lite file manager
MAX_LISTED_FILES = 300
MAX_LIST_DEPTH = 6


class FileManagerError(ValueError):
    """Raised when a file-manager operation is unsafe or cannot be completed."""


@dataclass(frozen=True)
class SiteFile:
    name: str
    relative_path: str
    is_dir: bool
    size: int
    modified_at: object | None
    editable: bool
    mime_type: str

    @property
    def display_size(self) -> str:
        value = float(self.size)
        for unit in ['B', 'KB', 'MB', 'GB']:
            if value < 1024 or unit == 'GB':
                if unit == 'B':
                    return f'{int(value)} {unit}'
                return f'{value:.1f} {unit}'
            value /= 1024
        return f'{value:.1f} GB'


def get_site_root(website) -> Path:
    """Return the resolved file-manager root for a website.

    Phase 37.3B.7.1:
    - Static/PHP sites keep the old document_root behaviour.
    - Django/Python sites may live under /home/<user>/apps/<domain>/.
    - Until the view passes request.user into file-manager helpers, this function
      uses Django/Python app_root as the admin-compatible fallback.
    """
    runtime_blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
        str(getattr(website, "document_root", "")),
    ]).lower()

    is_django_python = any(
        keyword in runtime_blob
        for keyword in ["python", "django", "flask", "fastapi", "wsgi", "asgi", "/apps/"]
    )

    if is_django_python:
        app_root = str(getattr(website, "app_root", "") or "").strip()
        document_root = str(getattr(website, "document_root", "") or "").strip()

        if app_root:
            return Path(app_root).resolve()

        if document_root and "/apps/" in document_root:
            doc = Path(document_root).resolve()
            parts = doc.parts
            if "apps" in parts:
                apps_index = parts.index("apps")
                if len(parts) > apps_index + 1:
                    return Path(*parts[:apps_index + 2]).resolve()

        if document_root:
            return Path(document_root).resolve()

        raise FileManagerError("This Django/Python website does not have an app root or document root configured.")

    if not website.document_root:
        raise FileManagerError('This website does not have a document root configured.')

    allowed_root = getattr(settings, 'PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel')
    try:
        return safe_path_under(Path(website.document_root), allowed_root, label='Document root')
    except SafetyError as exc:
        raise FileManagerError(str(exc)) from exc


def normalize_relative_path(raw_path: str) -> PurePosixPath:
    raw_path = (raw_path or '').strip().replace('\\', '/')
    if not raw_path:
        raise FileManagerError('A file path is required.')
    path = PurePosixPath(raw_path)
    if path.is_absolute():
        raise FileManagerError('Use a relative path, not an absolute path.')
    parts = [part for part in path.parts if part not in {'', '.'}]
    if not parts or any(part == '..' for part in parts):
        raise FileManagerError('Unsafe file path.')
    if any(part.startswith('.') for part in parts):
        raise FileManagerError('Hidden files and folders are not managed by the lite file manager.')
    return PurePosixPath(*parts)


def resolve_site_path(website, relative_path: str, *, must_exist: bool = False) -> Path:
    root = get_site_root(website)
    rel = normalize_relative_path(relative_path)
    target = safe_path_under(root / Path(*rel.parts), root, label='Website file path')
    if must_exist and not target.exists():
        raise FileManagerError('The requested file does not exist.')
    return target


def is_editable_file(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in EDITABLE_EXTENSIONS


def assert_upload_allowed(filename: str, size: int) -> PurePosixPath:
    rel = normalize_relative_path(filename)
    suffix = Path(rel.name).suffix.lower()
    if suffix in BLOCKED_EXTENSIONS:
        raise FileManagerError(f'Files ending in {suffix} are blocked by the lite file manager.')
    if size > MAX_UPLOAD_SIZE:
        raise FileManagerError('Uploaded file is too large for the lite file manager limit of 10 MB.')
    return rel


def list_site_files(website) -> tuple[list[SiteFile], bool]:
    root = get_site_root(website)
    if not root.exists():
        return ([], False)

    items: list[SiteFile] = []
    for path in sorted(root.rglob('*'), key=lambda p: str(p).lower()):
        try:
            rel = path.relative_to(root)
        except ValueError:
            continue
        if len(rel.parts) > MAX_LIST_DEPTH:
            continue
        if any(part.startswith('.') for part in rel.parts):
            continue
        if len(items) >= MAX_LISTED_FILES:
            break
        try:
            stat = path.stat()
        except OSError:
            continue
        mime, _ = mimetypes.guess_type(str(path))
        items.append(SiteFile(
            name=path.name,
            relative_path=rel.as_posix(),
            is_dir=path.is_dir(),
            size=0 if path.is_dir() else stat.st_size,
            modified_at=timezone.datetime.fromtimestamp(stat.st_mtime, tz=timezone.get_current_timezone()),
            editable=is_editable_file(path),
            mime_type=mime or ('directory' if path.is_dir() else 'application/octet-stream'),
        ))
    return (items, True)


def read_site_file(website, relative_path: str) -> tuple[str, Path]:
    path = resolve_site_path(website, relative_path, must_exist=True)
    if not is_editable_file(path):
        raise FileManagerError('This file type is not editable in the lite file manager.')
    try:
        return (path.read_text(encoding='utf-8'), path)
    except UnicodeDecodeError as exc:
        raise FileManagerError('This file is not valid UTF-8 text.') from exc


def write_site_file(website, relative_path: str, content: str, *, create: bool = False) -> Path:
    path = resolve_site_path(website, relative_path, must_exist=not create)
    if path.suffix.lower() not in EDITABLE_EXTENSIONS:
        raise FileManagerError('This file extension is not editable in the lite file manager.')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content or '', encoding='utf-8')
    return path


def upload_site_file(website, uploaded_file, destination_path: str | None = None) -> Path:
    target_name = destination_path or uploaded_file.name
    rel = assert_upload_allowed(target_name, uploaded_file.size)
    root = get_site_root(website)
    if not root.exists():
        raise FileManagerError('The website document root does not exist yet. Provision the website first.')
    target = safe_path_under(root / Path(*rel.parts), root, label='Upload path')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('wb') as handle:
        for chunk in uploaded_file.chunks():
            handle.write(chunk)
    return target


def delete_site_file(website, relative_path: str) -> Path:
    path = resolve_site_path(website, relative_path, must_exist=True)
    root = get_site_root(website)
    if path == root:
        raise FileManagerError('The website root cannot be deleted.')
    if path.is_dir():
        if any(path.iterdir()):
            raise FileManagerError('Only empty folders can be deleted by the lite file manager.')
        path.rmdir()
    else:
        path.unlink()
    return path


def get_php_readiness() -> dict:
    """Return read-only PHP runtime information useful for deployment checks."""
    php_binary = shutil.which('php')
    info = {
        'php_binary': php_binary or 'Not found',
        'php_cli_available': bool(php_binary),
        'pdo_mysql': False,
        'mysqli': False,
        'mysqlnd': False,
        'extensions': [],
        'error': '',
    }
    if not php_binary:
        info['error'] = 'PHP CLI was not found.'
        return info
    try:
        result = subprocess.run([php_binary, '-m'], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        info['error'] = str(exc)
        return info
    modules = sorted({line.strip() for line in result.stdout.splitlines() if line.strip() and not line.startswith('[')})
    info['extensions'] = modules
    lowered = {module.lower() for module in modules}
    info['pdo_mysql'] = 'pdo_mysql' in lowered
    info['mysqli'] = 'mysqli' in lowered
    info['mysqlnd'] = 'mysqlnd' in lowered
    if result.returncode != 0:
        info['error'] = result.stderr.strip() or 'php -m returned an error.'
    return info


# Phase 37.3B.7 compatibility helper.
def phase37_resolve_role_aware_root(website, user):
    return resolve_file_manager_root(website, user)


def phase37_safe_child_path(root_info, relative_path):
    rel = str(relative_path or "").strip().lstrip("/")
    candidate = (root_info.root / rel).resolve()
    return ensure_path_within_root(candidate, root_info.root)


# ---------------------------------------------------------------------------
# Phase 37.3B.7.1 — LXD-aware Django/Python file-manager connector
# ---------------------------------------------------------------------------
# The original File Manager Lite was designed for same-container Static/PHP
# sites. Django/Python sites may live in a separate hosting container such as
# django-pg01. These overrides keep the old behavior for Static/PHP sites and
# route Django/Python operations through LXD when PlazaPanel has LXD access.

try:
    from websites.lxd_file_manager import (
        resolve_lxd_root as _phase37_lxd_resolve_root,
        remote_list as _phase37_lxd_list,
        remote_read as _phase37_lxd_read,
        remote_write as _phase37_lxd_write,
        remote_upload as _phase37_lxd_upload,
        remote_delete as _phase37_lxd_delete,
        LXDFileManagerError as _Phase37LXDFileManagerError,
    )
except Exception:  # pragma: no cover - keeps old file manager alive if module missing
    _phase37_lxd_resolve_root = None
    _phase37_lxd_list = None
    _phase37_lxd_read = None
    _phase37_lxd_write = None
    _phase37_lxd_upload = None
    _phase37_lxd_delete = None
    _Phase37LXDFileManagerError = Exception

_phase37_local_get_site_root = get_site_root
_phase37_local_list_site_files = list_site_files
_phase37_local_read_site_file = read_site_file
_phase37_local_write_site_file = write_site_file
_phase37_local_upload_site_file = upload_site_file
_phase37_local_delete_site_file = delete_site_file


def _phase37_lxd_root_or_none(website, user=None):
    if not _phase37_lxd_resolve_root:
        return None
    try:
        return _phase37_lxd_resolve_root(website, user)
    except Exception as exc:
        raise FileManagerError(str(exc)) from exc


def get_site_root(website) -> Path:
    root_info = _phase37_lxd_root_or_none(website)
    if root_info:
        # Return the target-container path for display/backward compatibility.
        return Path(root_info.root)
    return _phase37_local_get_site_root(website)


def list_site_files(website) -> tuple[list[SiteFile], bool]:
    root_info = _phase37_lxd_root_or_none(website)
    if not root_info:
        return _phase37_local_list_site_files(website)
    try:
        raw_items, exists = _phase37_lxd_list(root_info)
    except _Phase37LXDFileManagerError as exc:
        raise FileManagerError(str(exc)) from exc

    items: list[SiteFile] = []
    for data in raw_items:
        try:
            modified = timezone.datetime.fromtimestamp(float(data.get('modified_at') or 0), tz=timezone.get_current_timezone())
        except Exception:
            modified = None
        items.append(SiteFile(
            name=data.get('name', ''),
            relative_path=data.get('relative_path', ''),
            is_dir=bool(data.get('is_dir')),
            size=int(data.get('size') or 0),
            modified_at=modified,
            editable=bool(data.get('editable')),
            mime_type=data.get('mime_type') or ('directory' if data.get('is_dir') else 'application/octet-stream'),
        ))
    return items, exists


def read_site_file(website, relative_path: str) -> tuple[str, Path]:
    root_info = _phase37_lxd_root_or_none(website)
    if not root_info:
        return _phase37_local_read_site_file(website, relative_path)
    try:
        content = _phase37_lxd_read(root_info, relative_path)
        return content, Path(root_info.root) / relative_path
    except _Phase37LXDFileManagerError as exc:
        raise FileManagerError(str(exc)) from exc


def write_site_file(website, relative_path: str, content: str, *, create: bool = False) -> Path:
    root_info = _phase37_lxd_root_or_none(website)
    if not root_info:
        return _phase37_local_write_site_file(website, relative_path, content, create=create)
    owner = str(getattr(website, 'system_user', '') or '').strip() or None
    try:
        return Path(_phase37_lxd_write(root_info, relative_path, content, owner=owner))
    except _Phase37LXDFileManagerError as exc:
        raise FileManagerError(str(exc)) from exc


def upload_site_file(website, uploaded_file, destination_path: str | None = None) -> Path:
    root_info = _phase37_lxd_root_or_none(website)
    if not root_info:
        return _phase37_local_upload_site_file(website, uploaded_file, destination_path)
    owner = str(getattr(website, 'system_user', '') or '').strip() or None
    try:
        return Path(_phase37_lxd_upload(root_info, uploaded_file, destination_path, owner=owner))
    except _Phase37LXDFileManagerError as exc:
        raise FileManagerError(str(exc)) from exc


def delete_site_file(website, relative_path: str) -> Path:
    root_info = _phase37_lxd_root_or_none(website)
    if not root_info:
        return _phase37_local_delete_site_file(website, relative_path)
    try:
        return Path(_phase37_lxd_delete(root_info, relative_path))
    except _Phase37LXDFileManagerError as exc:
        raise FileManagerError(str(exc)) from exc
