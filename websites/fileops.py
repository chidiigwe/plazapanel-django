"""Web-side wrapper for the per-site file manager (full version).

All filesystem work is delegated to the root helper
``/usr/local/bin/plazapanel-fileops`` (invoked through a narrow sudoers
rule), which re-validates the request and performs the operation as the
site's own system user. This module only decides WHICH root and user a
website maps to, stages uploads, and streams downloads.

Roots offered per website:
- Django pipeline sites (``/srv/plazapanel-apps/site-<pk>``): the current
  release directory and the persistent ``shared`` directory, both owned
  by the per-site user ``ppapp<pk>``.
- Other sites: the document root, owned by the site's system user.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import pwd
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from django.http import StreamingHttpResponse

from .file_manager import FileManagerError

logger = logging.getLogger(__name__)

HELPER_PATH = '/usr/local/bin/plazapanel-fileops'
STAGE_ROOT = Path('/tmp/plazapanel-fm-stage')
APPS_ROOT = Path('/srv/plazapanel-apps')
MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_UPLOAD_BYTES = 512 * 1024 * 1024  # per-file FM upload cap; mirrors the root helper and the deploy path

EDITABLE_EXTENSIONS = {
    '.py', '.html', '.htm', '.css', '.js', '.mjs', '.txt', '.md', '.json',
    '.xml', '.php', '.ini', '.conf', '.cfg', '.yaml', '.yml', '.toml',
    '.sh', '.env', '.htaccess', '.sql', '.csv',
}
ARCHIVE_EXTENSIONS = ('.zip', '.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tbz2', '.tar.xz', '.txz')


@dataclass(frozen=True)
class FMRoot:
    key: str
    label: str
    root: str
    user: str
    note: str = ''


def fm_roots(website) -> list[FMRoot]:
    roots: list[FMRoot] = []
    base = APPS_ROOT / f'site-{website.pk}'
    if base.is_dir():
        user = f'ppapp{website.pk}'
        release_root = None
        current = base / 'current'
        if current.is_symlink():
            release_name = Path(os.readlink(current)).name
            release_dir = base / 'releases' / release_name
            if release_dir.is_dir():
                release_root = FMRoot(
                    key='release',
                    label=f'Current release ({release_name})',
                    root=str(release_dir),
                    user=user,
                    note=('This is the code the site is serving now. Edits take '
                          'effect after the app restarts, and a redeploy '
                          'replaces the release — keep persistent files in '
                          'Shared data.'),
                )
        staging = base / 'staging'
        staging_root = None
        if staging.is_dir():
            staging_root = FMRoot(
                key='staging',
                label='Staging (deploy source)',
                root=str(staging),
                user=user,
                note=('Upload the project for the next deployment here: '
                      'manage.py and requirements.txt at the top level, or '
                      'inside one folder. When the files are ready, deploy '
                      'them from the Django Apps page — no ZIP needed.'),
            )
        shared = base / 'shared'
        shared_root = None
        if shared.is_dir():
            shared_root = FMRoot(
                key='shared',
                label='Shared data (persistent)',
                root=str(shared),
                user=user,
                note=('Persistent files for this site: its database, uploads '
                      'and environment. These survive redeploys and rollbacks.'),
            )
        if release_root is not None:
            roots = [release_root] + [r for r in (staging_root, shared_root) if r is not None]
        else:
            roots = [r for r in (staging_root, shared_root) if r is not None]
        if roots:
            return roots
    document_root = str(getattr(website, 'document_root', '') or '').strip()
    if document_root and Path(document_root).is_dir():
        owner = pwd.getpwuid(Path(document_root).stat().st_uid).pw_name
        user = str(getattr(website, 'system_user', '') or '').strip() or owner
        roots.append(FMRoot(
            key='docroot',
            label='Document root',
            root=document_root,
            user=user,
        ))
    return roots


def pick_root(website, key: str | None) -> FMRoot:
    roots = fm_roots(website)
    if not roots:
        raise FileManagerError(
            'This website has no managed files yet. Provision or deploy the '
            'website first.'
        )
    for candidate in roots:
        if candidate.key == key:
            return candidate
    return roots[0]


def _helper_env() -> dict:
    env = dict(os.environ)
    return env


CLEAN_FAILURE = 'The file operation could not be completed. Please try again.'
# A helper error that still smells like a raw Python exception (older
# helper builds formatted unexpected exceptions as "TypeName: [Errno n]
# ...") must never reach the user's screen: log it, show a sentence.
_RAW_ERROR_RE = re.compile(
    r'^\s*[A-Za-z_][\w.]*(?:Error|Exception|Exit|Interrupt)\s*:|\[Errno \d+\]'
)


def _helper_error(stderr: bytes, fallback: str) -> str:
    """Turn helper stderr into a user-safe message.

    The helper reports clean one-sentence errors via fail(); unexpected
    exceptions arrive as a generic 'error' plus a technical 'detail'.
    Either way the detail is logged here and only a sentence is shown.
    """
    text = stderr.decode('utf-8', 'replace').strip()
    message = text
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        message = parsed.get('error') or text
        detail = parsed.get('detail') or ''
        if detail:
            logger.error('File manager helper failure: %s', detail)
    if not message:
        return fallback
    if _RAW_ERROR_RE.search(message):
        logger.error('File manager helper failure: %s', message)
        return fallback
    return message


def run_op(fm_root: FMRoot, op: str, **params) -> dict:
    payload = {'root': fm_root.root, 'user': fm_root.user, 'op': op, **params}
    try:
        proc = subprocess.run(
            ['sudo', '-n', HELPER_PATH],
            input=json.dumps(payload).encode('utf-8'),
            capture_output=True,
            timeout=300,
            env=_helper_env(),
        )
    except OSError as exc:
        logger.error('File manager helper unavailable: %s', exc)
        raise FileManagerError(
            'The file manager is unavailable right now. Please try again.'
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise FileManagerError('The file operation timed out.') from exc
    if proc.returncode != 0:
        raise FileManagerError(_helper_error(proc.stderr, CLEAN_FAILURE))
    try:
        return json.loads(proc.stdout.decode('utf-8'))
    except ValueError as exc:
        raise FileManagerError('The file manager helper returned an invalid response.') from exc


def is_editable(name: str, size: int) -> bool:
    return Path(name).suffix.lower() in EDITABLE_EXTENSIONS and size <= MAX_TEXT_BYTES


def is_archive(name: str) -> bool:
    return name.lower().endswith(ARCHIVE_EXTENSIONS)


# ---------------------------------------------------------------------------
# Upload staging
# ---------------------------------------------------------------------------

def _ensure_stage_root() -> Path:
    STAGE_ROOT.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(STAGE_ROOT, 0o711)
    except OSError:
        pass
    return STAGE_ROOT


def stage_single(uploaded_file) -> Path:
    """Save one uploaded file into the staging area; return its path."""
    _ensure_stage_root()
    staging_dir = Path(tempfile.mkdtemp(prefix='up-', dir=STAGE_ROOT))
    target = staging_dir / 'payload'
    with open(target, 'wb') as handle:
        for chunk in uploaded_file.chunks():
            handle.write(chunk)
    os.chmod(staging_dir, 0o755)
    os.chmod(target, 0o644)
    return target


def stage_tree(pairs) -> Path:
    """Stage a folder upload.

    ``pairs`` is a list of (relative_path, uploaded_file). Returns the
    staging directory containing payload files plus manifest.json.
    """
    _ensure_stage_root()
    staging_dir = Path(tempfile.mkdtemp(prefix='tree-', dir=STAGE_ROOT))
    manifest = []
    for index, (relative_path, uploaded_file) in enumerate(pairs):
        staged_name = str(index)
        target = staging_dir / staged_name
        with open(target, 'wb') as handle:
            for chunk in uploaded_file.chunks():
                handle.write(chunk)
        os.chmod(target, 0o644)
        manifest.append({'staged': staged_name, 'path': relative_path})
    (staging_dir / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    os.chmod(staging_dir, 0o755)
    return staging_dir


def cleanup_staging(path: Path) -> None:
    try:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.parent.rmdir()
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Downloads (streamed through the helper)
# ---------------------------------------------------------------------------

def download_response(fm_root: FMRoot, relative_path: str, filename: str | None = None) -> StreamingHttpResponse:
    payload = {'root': fm_root.root, 'user': fm_root.user, 'op': 'download', 'path': relative_path}
    proc = subprocess.Popen(
        ['sudo', '-n', HELPER_PATH],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=_helper_env(),
    )
    proc.stdin.write(json.dumps(payload).encode('utf-8'))
    proc.stdin.close()

    first = proc.stdout.read(65536)
    if not first and proc.wait() != 0:
        raise FileManagerError(
            _helper_error(
                proc.stderr.read(),
                'The download could not be completed. Please try again.',
            )
        )

    name = filename or Path(relative_path).name or 'download'

    def stream():
        try:
            if first:
                yield first
            while True:
                chunk = proc.stdout.read(262144)
                if not chunk:
                    break
                yield chunk
        finally:
            proc.stdout.close()
            proc.wait()

    response = StreamingHttpResponse(stream(), content_type='application/octet-stream')
    response['Content-Disposition'] = f'attachment; filename="{name}"'
    return response


def encode_content(content: str) -> str:
    return base64.b64encode((content or '').encode('utf-8')).decode('ascii')
