"""Website deployment helpers for PlazaPanel Phase 20.

The deployment layer allows a site owner to upload a ZIP package and extract it
into that website's public_html directory. The implementation is intentionally
conservative: no absolute paths, no parent traversal, no hidden files, no server
side executable artifacts such as shell scripts, and all writes are confined to
the website document root.
"""

from __future__ import annotations

import os
import shutil
import tarfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory

from django.conf import settings
from django.utils import timezone

from server.safety import SafetyError, safe_path_under

from .file_manager import FileManagerError, get_site_root
from websites.php_versions import php_fpm_socket, safe_php_version, replace_php_socket

MAX_DEPLOY_ZIP_SIZE = 75 * 1024 * 1024  # 75 MB MVP limit
MAX_DEPLOY_FILES = 5000
BLOCKED_DEPLOY_EXTENSIONS = {
    '.sh', '.bash', '.zsh', '.py', '.pl', '.cgi', '.exe', '.bin', '.so', '.service', '.socket', '.timer'
}
BLOCKED_DEPLOY_NAMES = {'.env', 'db.sqlite3'}


class DeploymentError(ValueError):
    """Raised when a deployment package is unsafe or cannot be applied."""


@dataclass
class DeploymentReport:
    ok: bool
    output: str = ''
    error: str = ''
    files_deployed: int = 0
    backup_path: str = ''
    deployed_paths: list[str] = field(default_factory=list)


def _safe_zip_member_name(name: str) -> PurePosixPath | None:
    cleaned = (name or '').replace('\\', '/').strip('/')
    if not cleaned:
        return None
    rel = PurePosixPath(cleaned)
    if rel.is_absolute():
        raise DeploymentError(f'Unsafe ZIP path: {name}')
    parts = [part for part in rel.parts if part not in {'', '.'}]
    if not parts or any(part == '..' for part in parts):
        raise DeploymentError(f'Unsafe ZIP path: {name}')
    if any(part.startswith('.') for part in parts):
        raise DeploymentError(f'Hidden files/folders are blocked in deployment packages: {name}')
    if parts[-1] in BLOCKED_DEPLOY_NAMES:
        raise DeploymentError(f'{parts[-1]} is blocked in deployment packages.')
    suffix = Path(parts[-1]).suffix.lower()
    if suffix in BLOCKED_DEPLOY_EXTENSIONS:
        raise DeploymentError(f'Files ending in {suffix} are blocked in deployment packages.')
    return PurePosixPath(*parts)


def _is_within_root(path: Path, root: Path) -> Path:
    try:
        return safe_path_under(path, root, label='Deployment path')
    except SafetyError as exc:
        raise DeploymentError(str(exc)) from exc


def create_pre_deploy_backup(website) -> str:
    """Create a compressed backup of current public_html before deployment."""
    root = get_site_root(website)
    if not root.exists():
        raise DeploymentError('The website document root does not exist yet. Provision the website before deployment.')
    backup_root = Path(getattr(settings, 'PLAZAPANEL_BACKUP_ROOT', '/var/backups/plazapanel')) / website.domain
    backup_root.mkdir(parents=True, exist_ok=True)
    timestamp = timezone.now().strftime('%Y%m%d-%H%M%S')
    backup_path = backup_root / f'predeploy-{timestamp}.tar.gz'
    with tarfile.open(backup_path, 'w:gz') as archive:
        archive.add(root, arcname='public_html')
    return str(backup_path)


def clear_public_html(website) -> int:
    """Remove existing non-hidden files/folders from public_html."""
    root = get_site_root(website)
    if not root.exists():
        raise DeploymentError('The website document root does not exist yet. Provision the website before deployment.')
    removed = 0
    for child in root.iterdir():
        if child.name.startswith('.'):
            continue
        target = _is_within_root(child, root)
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        removed += 1
    return removed


def deploy_zip_to_site(website, uploaded_file, *, replace_existing: bool = False, backup_before_deploy: bool = True) -> DeploymentReport:
    """Deploy a ZIP archive into the website public_html directory."""
    root = get_site_root(website)
    if not root.exists():
        raise DeploymentError('The website document root does not exist yet. Provision the website before deployment.')
    if uploaded_file.size > MAX_DEPLOY_ZIP_SIZE:
        raise DeploymentError('The deployment ZIP is too large for the MVP limit of 75 MB.')
    if not uploaded_file.name.lower().endswith('.zip'):
        raise DeploymentError('Only .zip deployment packages are supported in Phase 20.')

    backup_path = ''
    deployed: list[str] = []
    try:
        with TemporaryDirectory() as tmp_dir:
            tmp_zip = Path(tmp_dir) / 'deployment.zip'
            with tmp_zip.open('wb') as handle:
                for chunk in uploaded_file.chunks():
                    handle.write(chunk)
            if not zipfile.is_zipfile(tmp_zip):
                raise DeploymentError('The uploaded file is not a valid ZIP archive.')

            with zipfile.ZipFile(tmp_zip) as archive:
                members = archive.infolist()
                if len(members) > MAX_DEPLOY_FILES:
                    raise DeploymentError(f'The deployment package contains too many files. Limit: {MAX_DEPLOY_FILES}.')
                safe_members: list[tuple[zipfile.ZipInfo, PurePosixPath]] = []
                for member in members:
                    rel = _safe_zip_member_name(member.filename)
                    if rel is None:
                        continue
                    safe_members.append((member, rel))
                if not safe_members:
                    raise DeploymentError('The ZIP package does not contain deployable files.')

                if backup_before_deploy:
                    backup_path = create_pre_deploy_backup(website)
                if replace_existing:
                    clear_public_html(website)

                for member, rel in safe_members:
                    destination = _is_within_root(root / Path(*rel.parts), root)
                    if member.is_dir():
                        destination.mkdir(parents=True, exist_ok=True)
                        continue
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member, 'r') as src, destination.open('wb') as dst:
                        shutil.copyfileobj(src, dst)
                    try:
                        os.chmod(destination, 0o644)
                    except OSError:
                        pass
                    deployed.append(rel.as_posix())
    except (zipfile.BadZipFile, OSError, FileManagerError, DeploymentError) as exc:
        if isinstance(exc, DeploymentError):
            raise
        raise DeploymentError(str(exc)) from exc

    preview = '\n'.join(deployed[:40])
    more = '' if len(deployed) <= 40 else f'\n...and {len(deployed) - 40} more file(s).'
    output = f'Deployed {len(deployed)} file(s) to {website.domain}.\n{preview}{more}'
    if backup_path:
        output += f'\nPre-deployment backup: {backup_path}'
    return DeploymentReport(ok=True, output=output, files_deployed=len(deployed), backup_path=backup_path, deployed_paths=deployed)
