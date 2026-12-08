"""LXD-aware website file-manager connector for PlazaPanel Phase 37.3B.7.1.

This module lets the website file manager operate on a target LXD container
instead of the PlazaPanel container's local filesystem. It is intentionally
small and conservative.
"""
from __future__ import annotations

import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from django.conf import settings


EDITABLE_EXTENSIONS = {'.html', '.htm', '.css', '.js', '.txt', '.md', '.json', '.xml', '.php', '.ini', '.conf', '.py', '.env'}
BLOCKED_REMOTE_PARTS = {'..', ''}
PROTECTED_NAMES = {
    '.plazapanel_pg_password',
    '.plazapanel_deployment_status.json',
}
PROTECTED_DIRS = {'env', 'venv', '.venv', '__pycache__'}
MAX_REMOTE_LISTED_FILES = 500
MAX_REMOTE_LIST_DEPTH = 8


class LXDFileManagerError(ValueError):
    pass


@dataclass(frozen=True)
class LXDFileManagerRoot:
    container: str
    root: str
    mode: str
    label: str
    public_only: bool
    warning: str = ''


def user_is_staff_admin(user) -> bool:
    return bool(getattr(user, 'is_superuser', False) or getattr(user, 'is_staff', False))


def is_django_python_site(website) -> bool:
    blob = ' '.join([
        str(getattr(website, 'runtime', '') or ''),
        str(getattr(website, 'app_template', '') or ''),
        str(getattr(website, 'django_project_name', '') or ''),
        str(getattr(website, 'django_project_module', '') or ''),
        str(getattr(website, 'django_wsgi_module', '') or ''),
        str(getattr(website, 'document_root', '') or ''),
        str(getattr(website, 'app_root', '') or ''),
    ]).lower()
    return any(k in blob for k in ['python', 'django', 'flask', 'fastapi', 'wsgi', 'asgi', '/apps/'])


def target_container_for(website) -> str:
    return (
        str(getattr(website, 'target_container', '') or '').strip()
        or str(getattr(settings, 'PLAZAPANEL_DJANGO_TARGET_CONTAINER', '') or '').strip()
        or os.getenv('PLAZAPANEL_DJANGO_TARGET_CONTAINER', '').strip()
        or 'django-pg01'
    )


def _infer_app_root_from_document_root(document_root: str) -> str:
    if not document_root:
        return ''
    p = PurePosixPath(document_root)
    parts = p.parts
    if 'apps' in parts:
        idx = parts.index('apps')
        if len(parts) > idx + 1:
            return str(PurePosixPath(*parts[:idx + 2]))
    return document_root


def resolve_lxd_root(website, user=None) -> LXDFileManagerRoot | None:
    if not is_django_python_site(website):
        return None

    container = target_container_for(website)
    app_root = str(getattr(website, 'app_root', '') or '').strip()
    document_root = str(getattr(website, 'document_root', '') or '').strip()
    if not app_root:
        app_root = _infer_app_root_from_document_root(document_root)
    if not app_root:
        raise LXDFileManagerError('Django/Python app root could not be resolved.')

    is_admin = user_is_staff_admin(user) if user is not None else True
    if is_admin:
        return LXDFileManagerRoot(
            container=container,
            root=app_root,
            mode='django_admin_lxd_app_root',
            label='Django app root in target container',
            public_only=False,
            warning='Admin mode: file operations target the Django app root inside the hosting container.',
        )

    client_root = f"{app_root.rstrip('/')}/source/public"
    return LXDFileManagerRoot(
        container=container,
        root=client_root,
        mode='django_client_lxd_public',
        label='Django public folder in target container',
        public_only=True,
        warning='Client mode: access is restricted to the Django public folder inside the hosting container.',
    )


def _clean_rel(relative_path: str | None) -> str:
    raw = (relative_path or '').strip().replace('\\', '/').lstrip('/')
    if not raw:
        return ''
    p = PurePosixPath(raw)
    parts = [part for part in p.parts if part not in {'', '.'}]
    if any(part in BLOCKED_REMOTE_PARTS or part == '..' for part in parts):
        raise LXDFileManagerError('Unsafe relative path.')
    if any(part.startswith('.') for part in parts):
        raise LXDFileManagerError('Hidden paths are protected.')
    return str(PurePosixPath(*parts)) if parts else ''


def _target_path(root: LXDFileManagerRoot, relative_path: str | None = '') -> str:
    rel = _clean_rel(relative_path)
    return f"{root.root.rstrip('/')}/{rel}" if rel else root.root.rstrip('/')


def is_protected_relative_path(relative_path: str | None) -> bool:
    rel = _clean_rel(relative_path)
    if not rel:
        return False
    parts = PurePosixPath(rel).parts
    if any(part in PROTECTED_DIRS for part in parts):
        return True
    if parts and parts[-1] in PROTECTED_NAMES:
        return True
    if parts and (parts[-1].endswith('.pyc') or parts[-1].endswith('.pem') or parts[-1].endswith('.key')):
        return True
    return False


def _run_lxc(args: list[str], *, input_bytes: bytes | None = None, timeout: int = 30) -> subprocess.CompletedProcess:
    if shutil.which('lxc') is None:
        raise LXDFileManagerError('lxc command is not available inside this PlazaPanel environment. Mount LXD access or use a host runner/agent.')
    result = subprocess.run(args, input=input_bytes, capture_output=True, timeout=timeout, check=False)
    if result.returncode != 0:
        stderr = result.stderr.decode('utf-8', errors='replace').strip()
        stdout = result.stdout.decode('utf-8', errors='replace').strip()
        raise LXDFileManagerError(stderr or stdout or f'Command failed: {args!r}')
    return result


def remote_root_exists(root: LXDFileManagerRoot) -> bool:
    result = subprocess.run(['lxc', 'exec', root.container, '--', 'test', '-d', root.root], capture_output=True, check=False)
    return result.returncode == 0


def remote_list(root: LXDFileManagerRoot) -> tuple[list[dict[str, Any]], bool]:
    code = r'''
import json, mimetypes, os, sys, time
from pathlib import Path
root = Path(sys.argv[1]).resolve()
max_depth = int(sys.argv[2])
max_items = int(sys.argv[3])
if not root.exists():
    print(json.dumps({"exists": False, "items": []}))
    raise SystemExit(0)
items = []
for path in sorted(root.rglob('*'), key=lambda p: str(p).lower()):
    try:
        rel = path.relative_to(root)
    except ValueError:
        continue
    if len(rel.parts) > max_depth:
        continue
    if any(part.startswith('.') for part in rel.parts):
        continue
    if len(items) >= max_items:
        break
    try:
        st = path.stat()
    except OSError:
        continue
    mime, _ = mimetypes.guess_type(str(path))
    suffix = path.suffix.lower()
    items.append({
        "name": path.name,
        "relative_path": rel.as_posix(),
        "is_dir": path.is_dir(),
        "size": 0 if path.is_dir() else st.st_size,
        "modified_at": st.st_mtime,
        "editable": path.is_file() and suffix in {'.html','.htm','.css','.js','.txt','.md','.json','.xml','.php','.ini','.conf','.py','.env'},
        "mime_type": mime or ('directory' if path.is_dir() else 'application/octet-stream'),
    })
print(json.dumps({"exists": True, "items": items}))
'''
    result = _run_lxc(['lxc', 'exec', root.container, '--', 'python3', '-c', code, root.root, str(MAX_REMOTE_LIST_DEPTH), str(MAX_REMOTE_LISTED_FILES)], timeout=45)
    data = json.loads(result.stdout.decode('utf-8'))
    return data.get('items', []), bool(data.get('exists'))


def remote_read(root: LXDFileManagerRoot, relative_path: str) -> str:
    rel = _clean_rel(relative_path)
    if is_protected_relative_path(rel):
        raise LXDFileManagerError('This protected file cannot be opened in the website file manager.')
    path = _target_path(root, rel)
    code = r'''
from pathlib import Path
import sys
p = Path(sys.argv[1])
if not p.exists() or not p.is_file():
    raise SystemExit('File does not exist.')
print(p.read_text(encoding='utf-8'), end='')
'''
    result = _run_lxc(['lxc', 'exec', root.container, '--', 'python3', '-c', code, path], timeout=30)
    return result.stdout.decode('utf-8')


def remote_write(root: LXDFileManagerRoot, relative_path: str, content: str, *, owner: str | None = None) -> str:
    rel = _clean_rel(relative_path)
    if is_protected_relative_path(rel):
        raise LXDFileManagerError('This protected path cannot be changed in the website file manager.')
    suffix = PurePosixPath(rel).suffix.lower()
    if suffix not in EDITABLE_EXTENSIONS:
        raise LXDFileManagerError('This file extension is not editable in the website file manager.')
    target = _target_path(root, rel)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', delete=False) as tmp:
        tmp.write(content or '')
        local_tmp = tmp.name
    try:
        _run_lxc(['lxc', 'file', 'push', local_tmp, f'{root.container}{target}'], timeout=60)
        if owner:
            _run_lxc(['lxc', 'exec', root.container, '--', 'chown', owner, target], timeout=20)
    finally:
        try:
            os.unlink(local_tmp)
        except OSError:
            pass
    return target


def remote_upload(root: LXDFileManagerRoot, uploaded_file, destination_path: str | None = None, *, owner: str | None = None) -> str:
    rel = _clean_rel(destination_path or uploaded_file.name)
    if is_protected_relative_path(rel):
        raise LXDFileManagerError('This protected path cannot be changed in the website file manager.')
    target = _target_path(root, rel)
    with tempfile.NamedTemporaryFile('wb', delete=False) as tmp:
        for chunk in uploaded_file.chunks():
            tmp.write(chunk)
        local_tmp = tmp.name
    try:
        _run_lxc(['lxc', 'exec', root.container, '--', 'mkdir', '-p', str(PurePosixPath(target).parent)], timeout=20)
        _run_lxc(['lxc', 'file', 'push', local_tmp, f'{root.container}{target}'], timeout=120)
        if owner:
            _run_lxc(['lxc', 'exec', root.container, '--', 'chown', owner, target], timeout=20)
    finally:
        try:
            os.unlink(local_tmp)
        except OSError:
            pass
    return target


def remote_delete(root: LXDFileManagerRoot, relative_path: str) -> str:
    rel = _clean_rel(relative_path)
    if not rel or is_protected_relative_path(rel):
        raise LXDFileManagerError('This path cannot be deleted in the website file manager.')
    target = _target_path(root, rel)
    code = r'''
from pathlib import Path
import sys
p = Path(sys.argv[1])
if not p.exists():
    raise SystemExit('Path does not exist.')
if p.is_dir():
    if any(p.iterdir()):
        raise SystemExit('Only empty folders can be deleted by the website file manager.')
    p.rmdir()
else:
    p.unlink()
print(str(p))
'''
    _run_lxc(['lxc', 'exec', root.container, '--', 'python3', '-c', code, target], timeout=30)
    return target
