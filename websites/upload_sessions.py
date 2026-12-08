"""Manifest-first upload sessions for the file manager.

An upload no longer starts with file bytes. The client first declares
the whole tree it intends to send — every folder (including empty
ones) and every file with its size — as a manifest. The server:

1. records the manifest as an :class:`UploadSession` (durable state),
2. creates the folder skeleton up front through the root helper, as
   the site's own system user,
3. reports which declared files are already on the server at the
   declared size (``present``) — that report is what makes an upload
   resumable: re-opening the same manifest re-opens the same session
   and only the missing or changed files travel again,
4. accepts the remaining files one per request, confirming each
   against the manifest as the root helper stores it, and
5. on completion, compares the tree on disk against the manifest and
   reports the verdict.

Progress is therefore always "confirmed versus manifest", on the
client and — because the session lives in the database — on any later
visit to the page. The legacy whole-tree endpoints in
:mod:`websites.file_views` remain as the no-JavaScript fallback; the
storage leg (stage one file, hand it to the root helper) is shared
with them and unchanged.
"""

from __future__ import annotations

import hashlib
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_GET, require_POST

from .file_manager import FileManagerError
from .file_views import _join, _setup
from .fileops import MAX_UPLOAD_BYTES, cleanup_staging, pick_root, run_op, stage_single
from .models import UploadEntry, UploadSession, Website
from .views import _require_file_access, owned_object_or_404

MAX_MANIFEST_DIRS = 5_000
MAX_MANIFEST_FILES = 50_000


def _clean_rel(raw):
    """Normalise a manifest-relative path, or return None if unsafe."""
    text = str(raw or '').replace('\\', '/')
    if '\x00' in text:
        return None
    parts = [p for p in text.split('/') if p not in ('', '.')]
    if not parts or any(p == '..' for p in parts):
        return None
    return '/'.join(parts)


def _fingerprint(root_key: str, base_path: str, dirs, files) -> str:
    payload = {
        'root': root_key,
        'base': base_path,
        'dirs': sorted(dirs),
        'files': sorted([f['path'], int(f['size'])] for f in files),
    }
    canonical = json.dumps(payload, sort_keys=True).encode('utf-8')
    return hashlib.sha256(canonical).hexdigest()


def _entry_payload(entry: UploadEntry) -> dict:
    return {
        'path': entry.rel_path,
        'dir': entry.is_dir,
        'size': entry.size,
        'state': entry.state,
        'error': entry.error,
    }


def _session_payload(session: UploadSession, *, include_entries: bool = True) -> dict:
    entries = list(session.entries.all())
    files = [e for e in entries if not e.is_dir]
    dirs = [e for e in entries if e.is_dir]
    expected = [e for e in files if e.state != UploadEntry.State.REFUSED]
    confirmed = [
        e for e in expected
        if e.state in (UploadEntry.State.CONFIRMED, UploadEntry.State.PRESENT)
    ]
    payload = {
        'id': session.pk,
        'state': session.state,
        'root': session.root_key,
        'base_path': session.base_path,
        'totals': {
            'files': len(expected),
            'bytes': sum(e.size for e in expected),
            'confirmed_files': len(confirmed),
            'confirmed_bytes': sum(e.size for e in confirmed),
            'present_files': sum(
                1 for e in expected if e.state == UploadEntry.State.PRESENT
            ),
            'failed': sum(
                1 for e in files if e.state == UploadEntry.State.FAILED
            ),
            'refused': sum(
                1 for e in files if e.state == UploadEntry.State.REFUSED
            ),
            'dirs': len(dirs),
            'dirs_confirmed': sum(
                1 for e in dirs if e.state == UploadEntry.State.CONFIRMED
            ),
        },
        'verify_report': session.verify_report or None,
    }
    if include_entries:
        payload['entries'] = [_entry_payload(e) for e in entries]
    return payload


def _session_for(request, pk, session_id) -> UploadSession:
    website = owned_object_or_404(
        Website.objects.select_related('created_by'), request.user, pk=pk
    )
    _require_file_access(request.user, website)
    return get_object_or_404(
        UploadSession, pk=session_id, website=website, created_by=request.user
    )


def _refresh_entry_states(session: UploadSession, fm_root) -> None:
    """Reconcile entry states with what is actually on the server.

    Folders are (re)created and marked confirmed; files already stored
    at exactly the declared size become ``present`` — they never need
    to travel again — and everything else returns to ``pending``.
    """
    entries = list(session.entries.all())
    dir_entries = [e for e in entries if e.is_dir]
    changed: list[UploadEntry] = []
    if dir_entries:
        result = run_op(
            fm_root,
            'mkdir_tree',
            paths=[_join(session.base_path, e.rel_path) for e in dir_entries],
        )
        statuses = result.get('results') or {}
        for entry in dir_entries:
            status = statuses.get(_join(session.base_path, entry.rel_path))
            if status in ('created', 'exists') and entry.state != UploadEntry.State.CONFIRMED:
                entry.state = UploadEntry.State.CONFIRMED
                entry.error = ''
                changed.append(entry)
    file_entries = [
        e for e in entries
        if not e.is_dir and e.state != UploadEntry.State.REFUSED
    ]
    if file_entries:
        result = run_op(
            fm_root,
            'stat_tree',
            paths=[_join(session.base_path, e.rel_path) for e in file_entries],
        )
        stats = result.get('results') or {}
        for entry in file_entries:
            info = stats.get(_join(session.base_path, entry.rel_path)) or {}
            present = (
                info.get('exists')
                and not info.get('is_dir')
                and not info.get('is_link')
                and info.get('size') == entry.size
            )
            new_state = (
                UploadEntry.State.PRESENT if present else UploadEntry.State.PENDING
            )
            if entry.state != new_state:
                entry.state = new_state
                entry.error = ''
                changed.append(entry)
    if changed:
        UploadEntry.objects.bulk_update(changed, ['state', 'error', 'updated_at'])


@login_required
@require_POST
def upload_session_create(request, pk):
    """Open (or re-open) an upload session from a posted manifest."""
    website, fm_root, current = _setup(request, pk)
    try:
        manifest = json.loads(request.POST.get('manifest') or '')
    except ValueError:
        return JsonResponse(
            {'error': 'The upload manifest was not valid JSON.'}, status=400
        )
    if not isinstance(manifest, dict):
        return JsonResponse({'error': 'The upload manifest was malformed.'}, status=400)
    dirs_in = manifest.get('dirs') or []
    files_in = manifest.get('files') or []
    if not isinstance(dirs_in, list) or not isinstance(files_in, list):
        return JsonResponse({'error': 'The upload manifest was malformed.'}, status=400)
    if len(dirs_in) > MAX_MANIFEST_DIRS or len(files_in) > MAX_MANIFEST_FILES:
        return JsonResponse(
            {'error': 'That tree is too large for one upload session.'}, status=400
        )
    dirs: list[str] = []
    for raw_dir in dirs_in:
        cleaned = _clean_rel(raw_dir)
        if cleaned is None:
            return JsonResponse(
                {'error': f'Unsafe folder path in the manifest: {raw_dir!r}'},
                status=400,
            )
        if cleaned not in dirs:
            dirs.append(cleaned)
    files: list[dict] = []
    seen: set[str] = set()
    for item in files_in:
        if not isinstance(item, dict):
            return JsonResponse(
                {'error': 'The upload manifest was malformed.'}, status=400
            )
        cleaned = _clean_rel(item.get('path'))
        if cleaned is None:
            return JsonResponse(
                {'error': f"Unsafe file path in the manifest: {item.get('path')!r}"},
                status=400,
            )
        try:
            size = int(item.get('size'))
        except (TypeError, ValueError):
            return JsonResponse(
                {'error': f'Bad size in the manifest for {cleaned}.'}, status=400
            )
        if size < 0:
            return JsonResponse(
                {'error': f'Bad size in the manifest for {cleaned}.'}, status=400
            )
        if cleaned in seen:
            continue
        seen.add(cleaned)
        files.append({'path': cleaned, 'size': size})

    base_path = current
    fingerprint = _fingerprint(fm_root.key, base_path, dirs, files)
    session = (
        UploadSession.objects.filter(
            website=website,
            created_by=request.user,
            fingerprint=fingerprint,
            state__in=UploadSession.REUSABLE_STATES,
        )
        .order_by('-updated_at')
        .first()
    )
    resumed = session is not None
    if session is None:
        session = UploadSession.objects.create(
            website=website,
            created_by=request.user,
            root_key=fm_root.key,
            base_path=base_path,
            fingerprint=fingerprint,
        )
        entries = [
            UploadEntry(session=session, rel_path=d, is_dir=True) for d in dirs
        ]
        for declared in files:
            refused = declared['size'] > MAX_UPLOAD_BYTES
            entries.append(
                UploadEntry(
                    session=session,
                    rel_path=declared['path'],
                    size=declared['size'],
                    state=(
                        UploadEntry.State.REFUSED if refused
                        else UploadEntry.State.PENDING
                    ),
                    error=(
                        'larger than the 512 MB per-file limit' if refused else ''
                    ),
                )
            )
        UploadEntry.objects.bulk_create(entries)
    try:
        _refresh_entry_states(session, fm_root)
    except FileManagerError as exc:
        payload = _session_payload(session)
        return JsonResponse({'error': str(exc), 'session': payload}, status=400)
    payload = _session_payload(session)
    payload['resumed'] = resumed
    return JsonResponse({'session': payload})


@login_required
@require_GET
def upload_session_state(request, pk, session_id):
    session = _session_for(request, pk, session_id)
    return JsonResponse({'session': _session_payload(session)})


@login_required
@require_POST
def upload_session_file(request, pk, session_id):
    """Store one file against the session's manifest and confirm it."""
    session = _session_for(request, pk, session_id)
    if session.state not in UploadSession.REUSABLE_STATES:
        return JsonResponse(
            {'error': 'This upload session is closed.'}, status=409
        )
    fm_root = pick_root(session.website, session.root_key)
    rel = _clean_rel(request.POST.get('rel_path'))
    if rel is None:
        return JsonResponse({'error': 'Unsafe file path.'}, status=400)
    entry = session.entries.filter(rel_path=rel, is_dir=False).first()
    if entry is None:
        return JsonResponse(
            {'error': 'That file is not in the upload manifest.'}, status=404
        )
    uploaded = request.FILES.get('uploaded_file')
    if uploaded is None:
        return JsonResponse({'error': 'Choose a file to upload.'}, status=400)

    def _reply():
        return JsonResponse({
            'entry': _entry_payload(entry),
            'session': _session_payload(session, include_entries=False),
        })

    if uploaded.size > MAX_UPLOAD_BYTES:
        entry.state = UploadEntry.State.FAILED
        entry.error = 'larger than the 512 MB per-file limit'
        entry.save(update_fields=['state', 'error', 'updated_at'])
        return _reply()
    staging = None
    try:
        staging = stage_single(uploaded)
        result = run_op(
            fm_root,
            'upload',
            staging=str(staging),
            path=_join(session.base_path, rel),
        )
    except FileManagerError as exc:
        entry.state = UploadEntry.State.FAILED
        entry.error = str(exc)
        entry.save(update_fields=['state', 'error', 'updated_at'])
        return _reply()
    finally:
        if staging is not None:
            cleanup_staging(staging)
    entry.state = UploadEntry.State.CONFIRMED
    entry.size = result.get('size', uploaded.size)
    entry.error = ''
    entry.save(update_fields=['state', 'size', 'error', 'updated_at'])
    if session.state == UploadSession.State.OPEN:
        session.state = UploadSession.State.UPLOADING
        session.save(update_fields=['state', 'updated_at'])
    return _reply()


@login_required
@require_POST
def upload_session_complete(request, pk, session_id):
    """Verify the tree on disk against the manifest; record the verdict."""
    session = _session_for(request, pk, session_id)
    fm_root = pick_root(session.website, session.root_key)
    entries = list(session.entries.all())
    try:
        result = run_op(
            fm_root,
            'stat_tree',
            paths=[_join(session.base_path, e.rel_path) for e in entries],
        )
    except FileManagerError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    stats = result.get('results') or {}
    missing: list[str] = []
    wrong_size: list[dict] = []
    dirs_missing: list[str] = []
    verified_files = 0
    expected_files = 0
    changed: list[UploadEntry] = []
    for entry in entries:
        info = stats.get(_join(session.base_path, entry.rel_path)) or {}
        if entry.is_dir:
            if not (info.get('exists') and info.get('is_dir')):
                dirs_missing.append(entry.rel_path)
            continue
        if entry.state == UploadEntry.State.REFUSED:
            continue
        expected_files += 1
        if not info.get('exists') or info.get('is_dir') or info.get('is_link'):
            missing.append(entry.rel_path)
            if entry.state in (UploadEntry.State.CONFIRMED, UploadEntry.State.PRESENT):
                entry.state = UploadEntry.State.FAILED
                entry.error = 'Missing at the completion check.'
                changed.append(entry)
        elif info.get('size') != entry.size:
            wrong_size.append({
                'path': entry.rel_path,
                'expected': entry.size,
                'actual': info.get('size'),
            })
            if entry.state in (UploadEntry.State.CONFIRMED, UploadEntry.State.PRESENT):
                entry.state = UploadEntry.State.FAILED
                entry.error = 'Size on the server differs from the manifest.'
                changed.append(entry)
        else:
            verified_files += 1
    if changed:
        UploadEntry.objects.bulk_update(changed, ['state', 'error', 'updated_at'])
    report = {
        'files_expected': expected_files,
        'files_verified': verified_files,
        'missing': missing[:50],
        'missing_count': len(missing),
        'wrong_size': wrong_size[:50],
        'wrong_size_count': len(wrong_size),
        'dirs_expected': sum(1 for e in entries if e.is_dir),
        'dirs_missing': dirs_missing[:50],
        'dirs_missing_count': len(dirs_missing),
    }
    session.verify_report = report
    session.state = (
        UploadSession.State.COMPLETE
        if not (missing or wrong_size or dirs_missing)
        else UploadSession.State.INCOMPLETE
    )
    session.save(update_fields=['verify_report', 'state', 'updated_at'])
    payload = _session_payload(session)
    payload['report'] = report
    return JsonResponse({'session': payload, 'report': report})


@login_required
@require_POST
def upload_session_abandon(request, pk, session_id):
    session = _session_for(request, pk, session_id)
    if session.state != UploadSession.State.COMPLETE:
        session.state = UploadSession.State.ABANDONED
        session.save(update_fields=['state', 'updated_at'])
    return JsonResponse({'session': _session_payload(session, include_entries=False)})
