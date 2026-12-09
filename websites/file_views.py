"""Full file-manager views (per website).

Every filesystem operation is delegated to websites.fileops, which runs
it through the root helper as the site's own system user. These views
only handle authorisation, staging, messages and navigation state
(``root`` = which managed root, ``path`` = current directory inside it).
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from server.php_versions import get_php_info

from .file_manager import FileManagerError, get_php_readiness
from .fileops import (
    MAX_UPLOAD_BYTES,
    cleanup_staging,
    download_response,
    encode_content,
    fm_roots,
    is_archive,
    is_editable,
    pick_root,
    run_op,
    stage_single,
    stage_tree,
)
from .forms import WebsiteFileCreateForm, WebsiteFileEditForm, WebsiteFileUploadForm
from .models import UploadSession, Website
from .views import _provisioning_context, _require_file_access, owned_object_or_404


def _join(directory: str, name: str) -> str:
    directory = (directory or '').strip().strip('/')
    name = (name or '').strip().strip('/')
    return f'{directory}/{name}' if directory else name


def _parent(path: str) -> str:
    path = (path or '').strip().strip('/')
    return path.rsplit('/', 1)[0] if '/' in path else ''


def _browse_url(website, fm_root, path: str) -> str:
    url = reverse('websites:files', kwargs={'pk': website.pk})
    return f'{url}?root={fm_root.key}&path={quote(path or "")}'


def _setup(request, pk):
    website = owned_object_or_404(
        Website.objects.select_related('created_by'), request.user, pk=pk
    )
    _require_file_access(request.user, website)
    root_key = request.POST.get('root') or request.GET.get('root')
    fm_root = pick_root(website, root_key)
    current = (request.POST.get('path') or request.GET.get('path') or '').strip().strip('/')
    return website, fm_root, current


def _fail(request, website, fm_root, current, exc):
    messages.error(request, str(exc))
    return redirect(_browse_url(website, fm_root, current))


@login_required
def fm_browse(request, pk):
    try:
        website, fm_root, current = _setup(request, pk)
    except FileManagerError as exc:
        website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
        context = {
            'active_nav': 'websites',
            'website': website,
            'manager_error': str(exc),
            'max_upload_bytes': MAX_UPLOAD_BYTES,
            'roots': [],
            'entries': [],
            'upload_form': WebsiteFileUploadForm(),
            'php_readiness': get_php_readiness(),
            'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
        }
        context.update(_provisioning_context())
        return render(request, 'websites/files.html', context)
    manager_error = ''
    entries = []
    try:
        result = run_op(fm_root, 'list', path=current)
        from datetime import datetime

        from django.template.defaultfilters import filesizeformat
        from django.utils import timezone as dj_timezone

        for entry in result.get('entries', []):
            rel = _join(current, entry['name'])
            entry['relative_path'] = rel
            entry['editable'] = (not entry['is_dir']) and is_editable(entry['name'], entry['size'])
            entry['archive'] = (not entry['is_dir']) and is_archive(entry['name'])
            entry['display_size'] = '—' if entry['is_dir'] else filesizeformat(entry['size'])
            entry['modified_display'] = dj_timezone.make_aware(
                datetime.fromtimestamp(entry['mtime'])
            ).strftime('%Y-%m-%d %H:%M') if entry.get('mtime') else ''
            entries.append(entry)
    except FileManagerError as exc:
        if current and str(exc) == 'Not a directory.':
            # The path names a file (a mistyped URL, or a stale link):
            # land on the file's folder, where its actions live, rather
            # than an error page state.
            messages.info(
                request,
                f'{Path(current).name} is a file, not a folder — '
                'showing its folder instead.',
            )
            return redirect(_browse_url(website, fm_root, _parent(current)))
        manager_error = str(exc)
    breadcrumbs = []
    accumulated = ''
    for part in [p for p in current.split('/') if p]:
        accumulated = _join(accumulated, part)
        breadcrumbs.append({'label': part, 'path': accumulated})
    upload_session = (
        UploadSession.objects.filter(
            website=website,
            created_by=request.user,
            root_key=fm_root.key,
            base_path=current,
            state__in=UploadSession.REUSABLE_STATES,
        )
        .order_by('-updated_at')
        .first()
    )
    context = {
        'active_nav': 'websites',
        'website': website,
        'roots': fm_roots(website),
        'fm_root': fm_root,
        'current_path': current,
        'parent_path': _parent(current) if current else None,
        'breadcrumbs': breadcrumbs,
        'entries': entries,
        'manager_error': manager_error,
        'upload_session': upload_session,
        'max_upload_bytes': MAX_UPLOAD_BYTES,
        'upload_form': WebsiteFileUploadForm(),
        'php_readiness': get_php_readiness(),
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/files.html', context)


@login_required
@require_POST
def fm_upload(request, pk):
    website, fm_root, current = _setup(request, pk)
    files = request.FILES.getlist('uploaded_file')
    xhr = request.headers.get('X-Requested-With') == 'XMLHttpRequest'
    results = []

    def _respond():
        # XHR callers (the file-manager upload queue) get a machine-readable
        # per-file verdict: a file counts as uploaded ONLY when it appears in
        # "uploaded", which happens exclusively after the root helper has
        # stored it. Native form posts keep the messages + redirect flow.
        if xhr:
            return JsonResponse({
                'uploaded': [r['name'] for r in results if r['ok']],
                'errors': [
                    {'name': r['name'], 'error': r['error']}
                    for r in results if not r['ok']
                ],
                'results': results,
            })
        return None

    if not files:
        messages.error(request, 'Choose a file to upload.')
        results.append({'name': '', 'ok': False, 'size': None,
                        'error': 'Choose a file to upload.'})
        return _respond() or redirect(_browse_url(website, fm_root, current))
    destination = (request.POST.get('destination_path') or '').strip()
    uploaded_labels = []
    last_parent = current
    for uploaded in files:
        name = Path(uploaded.name).name
        if uploaded.size > MAX_UPLOAD_BYTES:
            messages.error(
                request,
                f'{name} is larger than the 512 MB per-file limit and was not uploaded.',
            )
            results.append({
                'name': name, 'ok': False, 'size': None,
                'error': 'larger than the 512 MB per-file limit',
            })
            continue
        if destination and len(files) == 1:
            dest_rel = destination
        elif destination:
            # With several files the destination is treated as a folder.
            dest_rel = _join(destination, name)
        else:
            dest_rel = _join(current, name)
        staging = None
        try:
            staging = stage_single(uploaded)
            result = run_op(fm_root, 'upload', staging=str(staging), path=dest_rel)
        except FileManagerError as exc:
            messages.error(request, f'{name}: {exc}')
            results.append({'name': dest_rel, 'ok': False, 'size': None,
                            'error': str(exc)})
        else:
            uploaded_labels.append((dest_rel, result.get('size', 0)))
            results.append({'name': dest_rel, 'ok': True,
                            'size': result.get('size', 0), 'error': None})
            last_parent = _parent(dest_rel)
        finally:
            if staging is not None:
                cleanup_staging(staging)
    if len(uploaded_labels) == 1:
        dest_rel, size = uploaded_labels[0]
        messages.success(request, f'Uploaded {dest_rel} ({size} bytes).')
    elif uploaded_labels:
        names = ', '.join(dest for dest, _size in uploaded_labels)
        messages.success(
            request, f'Uploaded {len(uploaded_labels)} files: {names}.'
        )
    return _respond() or redirect(_browse_url(website, fm_root, last_parent))


@login_required
@require_POST
def fm_upload_folder(request, pk):
    website, fm_root, current = _setup(request, pk)
    files = request.FILES.getlist('folder_files')
    paths = request.POST.getlist('folder_paths')
    if not files or len(files) != len(paths):
        messages.error(request, 'Choose a folder to upload.')
        return redirect(_browse_url(website, fm_root, current))
    if len(files) > 2000:
        messages.error(request, 'Folder uploads are limited to 2,000 files at a time.')
        return redirect(_browse_url(website, fm_root, current))
    pairs = []
    for rel, uploaded in zip(paths, files):
        if uploaded.size > MAX_UPLOAD_BYTES:
            messages.error(
                request,
                f'{rel} is larger than the 512 MB per-file limit and was skipped.',
            )
            continue
        pairs.append((_join(current, rel), uploaded))
    if not pairs:
        return redirect(_browse_url(website, fm_root, current))
    staging_dir = None
    try:
        staging_dir = stage_tree(pairs)
        result = run_op(fm_root, 'upload_tree', staging_dir=str(staging_dir))
        messages.success(request, f'Uploaded {result.get("copied", 0)} files from the folder.')
    except FileManagerError as exc:
        return _fail(request, website, fm_root, current, exc)
    finally:
        if staging_dir is not None:
            cleanup_staging(staging_dir)
    return redirect(_browse_url(website, fm_root, current))


@login_required
def fm_create(request, pk):
    website, fm_root, current = _setup(request, pk)
    if request.method == 'POST':
        form = WebsiteFileCreateForm(request.POST)
        if form.is_valid():
            relative = form.cleaned_data['path'].strip()
            try:
                run_op(fm_root, 'write', path=relative,
                       content_b64=encode_content(form.cleaned_data.get('content') or ''),
                       create=True)
            except FileManagerError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, f'Created {relative}.')
                return redirect(_browse_url(website, fm_root, _parent(relative)))
    else:
        initial = {'path': _join(current, '') + ('/' if current else '')}
        form = WebsiteFileCreateForm(initial=initial)
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'mode': 'create',
        'file_path': '',
        'fm_root': fm_root,
        'current_path': current,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/file_form.html', context)


@login_required
@require_POST
def fm_mkdir(request, pk):
    website, fm_root, current = _setup(request, pk)
    name = (request.POST.get('name') or '').strip()
    try:
        run_op(fm_root, 'mkdir', path=_join(current, name))
        messages.success(request, f'Folder {name} created.')
    except FileManagerError as exc:
        return _fail(request, website, fm_root, current, exc)
    return redirect(_browse_url(website, fm_root, current))


@login_required
def fm_edit(request, pk):
    website, fm_root, current = _setup(request, pk)
    relative = (request.GET.get('file') or request.POST.get('path') or '').strip().strip('/')
    if not relative:
        raise Http404('File path required')
    if request.method == 'POST':
        form = WebsiteFileEditForm(request.POST)
        if form.is_valid():
            try:
                run_op(fm_root, 'write', path=form.cleaned_data['path'],
                       content_b64=encode_content(form.cleaned_data.get('content') or ''),
                       create=False)
            except FileManagerError as exc:
                messages.error(request, str(exc))
            else:
                messages.success(request, f'Updated {relative}.')
                return redirect(_browse_url(website, fm_root, _parent(relative)))
    else:
        try:
            result = run_op(fm_root, 'read', path=relative)
        except FileManagerError as exc:
            return _fail(request, website, fm_root, _parent(relative), exc)
        form = WebsiteFileEditForm(initial={'path': relative, 'content': result.get('content', '')})
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'mode': 'edit',
        'file_path': relative,
        'fm_root': fm_root,
        'current_path': _parent(relative),
    }
    context.update(_provisioning_context())
    return render(request, 'websites/file_form.html', context)


@login_required
def fm_delete(request, pk):
    website, fm_root, current = _setup(request, pk)
    relative = (request.GET.get('file') or request.POST.get('path') or '').strip().strip('/')
    if not relative:
        raise Http404('File path required')
    if request.method == 'POST':
        try:
            run_op(fm_root, 'delete', path=relative)
            messages.success(request, f'Deleted {relative}.')
        except FileManagerError as exc:
            messages.error(request, str(exc))
        return redirect(_browse_url(website, fm_root, _parent(relative)))
    context = {
        'active_nav': 'websites',
        'website': website,
        'file_path': relative,
        'fm_root': fm_root,
        'current_path': _parent(relative),
    }
    context.update(_provisioning_context())
    return render(request, 'websites/file_delete.html', context)


@login_required
@require_POST
def fm_rename(request, pk):
    website, fm_root, current = _setup(request, pk)
    relative = (request.POST.get('path') or '').strip().strip('/')
    new_name = (request.POST.get('new_name') or '').strip()
    try:
        run_op(fm_root, 'rename', path=relative, new_name=new_name)
        messages.success(request, f'Renamed to {new_name}.')
    except FileManagerError as exc:
        return _fail(request, website, fm_root, _parent(relative), exc)
    return redirect(_browse_url(website, fm_root, _parent(relative)))


@login_required
@require_POST
def fm_copy(request, pk):
    return _copy_move(request, pk, 'copy')


@login_required
@require_POST
def fm_move(request, pk):
    return _copy_move(request, pk, 'move')


def _copy_move(request, pk, op):
    website, fm_root, current = _setup(request, pk)
    relative = (request.POST.get('path') or '').strip().strip('/')
    dest_dir = (request.POST.get('dest_dir') or '').strip().strip('/')
    try:
        run_op(fm_root, op, path=relative, dest_dir=dest_dir)
        messages.success(request, f'{"Copied" if op == "copy" else "Moved"} {relative} to {dest_dir or "the root"}.')
    except FileManagerError as exc:
        return _fail(request, website, fm_root, _parent(relative), exc)
    return redirect(_browse_url(website, fm_root, dest_dir))


@login_required
@require_POST
def fm_zip(request, pk):
    website, fm_root, current = _setup(request, pk)
    selected = [p.strip().strip('/') for p in request.POST.getlist('selected') if p.strip()]
    archive_name = (request.POST.get('archive_name') or 'archive.zip').strip()
    if not archive_name.lower().endswith('.zip'):
        archive_name += '.zip'
    try:
        result = run_op(fm_root, 'zip', paths=selected, archive=_join(current, archive_name))
        messages.success(request, f'Created {archive_name} ({result.get("size", 0)} bytes).')
    except FileManagerError as exc:
        return _fail(request, website, fm_root, current, exc)
    return redirect(_browse_url(website, fm_root, current))


@login_required
@require_POST
def fm_extract(request, pk):
    website, fm_root, current = _setup(request, pk)
    relative = (request.POST.get('path') or '').strip().strip('/')
    dest_dir = (request.POST.get('dest_dir') or _parent(relative)).strip().strip('/')
    try:
        result = run_op(fm_root, 'extract', path=relative, dest_dir=dest_dir)
        note = f'Extracted {result.get("extracted", 0)} files from {relative}.'
        if result.get('skipped_junk'):
            note += f' Skipped {result["skipped_junk"]} bundled generated files (virtual environments, caches).'
        messages.success(request, note)
    except FileManagerError as exc:
        return _fail(request, website, fm_root, _parent(relative), exc)
    return redirect(_browse_url(website, fm_root, dest_dir))


@login_required
def fm_download(request, pk):
    website, fm_root, current = _setup(request, pk)
    relative = (request.GET.get('file') or '').strip().strip('/')
    if not relative:
        raise Http404('File path required')
    filename = Path(relative).name
    if request.GET.get('zip') == '1':
        filename += '.zip'
    try:
        return download_response(fm_root, relative, filename=filename)
    except FileManagerError as exc:
        return _fail(request, website, fm_root, _parent(relative), exc)
