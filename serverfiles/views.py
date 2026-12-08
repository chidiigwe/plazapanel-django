# Phase 51: object-level access helpers imported for resource-view enforcement.
from __future__ import annotations

from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse

from .forms import CreateForm, EditFileForm, PathForm, UploadForm
from .safety import (
    allowed_roots,
    create_directory,
    delete_path,
    is_editable_text,
    list_directory,
    read_text_file,
    require_superuser,
    resolve_server_path,
    upload_file,
    write_text_file,
)


from .phase38_2 import backup_before_change, get_path_risk, list_recent_backups, log_server_file_action
def _is_superuser(user):
    return user.is_authenticated and user.is_superuser


def _log_task(request, title: str, status: str = "success", details: str = "") -> None:
    try:
        from tasklog.models import TaskLog
        TaskLog.objects.create(title=title, status=status, output=details, created_by=request.user)
    except Exception:
        try:
            from tasklog.models import ServerTaskLog
            ServerTaskLog.objects.create(action=title, status=status, output=details, user=request.user)
        except Exception:
            pass


@login_required
@user_passes_test(_is_superuser)
def server_file_browser(request):
    require_superuser(request.user)
    raw_path = request.GET.get("path") or "/home"
    try:
        current_path = resolve_server_path(raw_path)
        items = list_directory(current_path)
        error = ""
    except Exception as exc:
        current_path = Path("/home")
        items = []
        error = str(exc)

    context = {
        "current_path": str(current_path),
        "path": str(current_path),
        "parent_path": str(current_path.parent) if str(current_path) != "/" else str(current_path),
        "items": items,
        "allowed_roots": allowed_roots(),
        "path_form": PathForm(initial={"path": str(current_path)}),
        "create_form": CreateForm(initial={"current_path": str(current_path)}),
        "upload_form": UploadForm(initial={"current_path": str(current_path)}),
        "error": error,
    }
    return render(request, "serverfiles/browser.html", context)


@login_required
@user_passes_test(_is_superuser)
def edit_file(request):
    require_superuser(request.user)
    raw_path = request.GET.get("path") or request.POST.get("path")
    if not raw_path:
        raise Http404("Missing file path")
    path = resolve_server_path(raw_path)
    if request.method == "POST":
        form = EditFileForm(request.POST)
        if form.is_valid():
            try:
                saved = write_text_file(path, form.cleaned_data["content"])
                _log_task(request, f"Edit server file {saved}", "success", f"Edited {saved}")
                messages.success(request, "File saved. A backup was created before writing when the file existed.")
                return redirect(f"{reverse('serverfiles:browser')}?path={saved.parent}")
            except Exception as exc:
                _log_task(request, f"Edit server file {path}", "failed", str(exc))
                messages.error(request, str(exc))
    else:
        content = read_text_file(path)
        form = EditFileForm(initial={"path": str(path), "content": content})
    return render(request, "serverfiles/edit.html", {"form": form, "path": path, "editable": is_editable_text(path) and not get_path_risk(path).read_only, "path_risk": get_path_risk(path)})


@login_required
@user_passes_test(_is_superuser)
def create_item(request):
    require_superuser(request.user)
    if request.method != "POST":
        return redirect("serverfiles:browser")
    form = CreateForm(request.POST)
    if form.is_valid():
        base = resolve_server_path(form.cleaned_data["current_path"])
        target = resolve_server_path(str(base / form.cleaned_data["name"]))
        try:
            if form.cleaned_data["kind"] == "folder":
                create_directory(target)
            else:
                write_text_file(target, "")
            _log_task(request, f"Create server {form.cleaned_data['kind']} {target}")
            messages.success(request, "Created successfully.")
        except Exception as exc:
            _log_task(request, f"Create server item {target}", "failed", str(exc))
            messages.error(request, str(exc))
        return redirect(f"{reverse('serverfiles:browser')}?path={base}")
    messages.error(request, "Invalid create request.")
    return redirect("serverfiles:browser")


@login_required
@user_passes_test(_is_superuser)
def upload_item(request):
    require_superuser(request.user)
    if request.method != "POST":
        return redirect("serverfiles:browser")
    form = UploadForm(request.POST, request.FILES)
    if form.is_valid():
        base = resolve_server_path(form.cleaned_data["current_path"])
        uploaded = form.cleaned_data["file"]
        name = form.cleaned_data.get("destination_name") or uploaded.name
        target = resolve_server_path(str(base / name))
        try:
            upload_file(target, uploaded)
            _log_task(request, f"Upload server file {target}")
            messages.success(request, "Uploaded successfully.")
        except Exception as exc:
            _log_task(request, f"Upload server file {target}", "failed", str(exc))
            messages.error(request, str(exc))
        return redirect(f"{reverse('serverfiles:browser')}?path={base}")
    messages.error(request, "Invalid upload request.")
    return redirect("serverfiles:browser")


@login_required
@user_passes_test(_is_superuser)
def delete_item(request):
    require_superuser(request.user)
    if request.method != "POST":
        return redirect("serverfiles:browser")
    raw_path = request.POST.get("path")
    path = resolve_server_path(raw_path)
    parent = path.parent
    confirm = request.POST.get("confirm") == "DELETE"
    if not confirm:
        messages.error(request, "Type DELETE to confirm deletion.")
        return redirect(f"{reverse('serverfiles:browser')}?path={parent}")
    try:
        delete_path(path)
        _log_task(request, f"Delete server path {path}")
        messages.success(request, "Deleted successfully. A backup was created first.")
    except Exception as exc:
        _log_task(request, f"Delete server path {path}", "failed", str(exc))
        messages.error(request, str(exc))
    return redirect(f"{reverse('serverfiles:browser')}?path={parent}")


@login_required
@user_passes_test(_is_superuser)
def download_file(request):
    require_superuser(request.user)
    raw_path = request.GET.get("path")
    path = resolve_server_path(raw_path)
    if not path.is_file():
        raise Http404("Not a file")
    return FileResponse(path.open("rb"), as_attachment=True, filename=path.name)


# ---- Phase 38.2 Server File Manager safety views ----
from django.contrib.admin.views.decorators import staff_member_required as _phase38_staff_member_required
from django.contrib.auth.decorators import user_passes_test as _phase38_user_passes_test
from django.shortcuts import redirect as _phase38_redirect
from django.shortcuts import render as _phase38_render
from django.contrib import messages as _phase38_messages
from permissions.resource_access import resource_queryset_for_user, get_resource_or_403, ensure_object_access, ensure_destructive_access, ensure_server_file_access


def _phase38_superuser_required(view_func):
    return _phase38_user_passes_test(lambda u: u.is_active and u.is_superuser)(view_func)


@_phase38_superuser_required
def server_file_backups(request):
    backups = list_recent_backups(limit=80)
    return _phase38_render(request, "serverfiles/backups.html", {"backups": backups})


@_phase38_superuser_required
def delete_file_confirm(request):
    raw_path = request.GET.get("path") or request.POST.get("path") or "/home"
    path = Path(str(raw_path)).expanduser().resolve()
    risk = get_path_risk(path)
    if risk.read_only:
        _phase38_messages.error(request, "This protected path cannot be deleted from the browser.")
        return _phase38_redirect("serverfiles:browser")
    if request.method == "POST":
        parent = path.parent
        try:
            backup = backup_before_change(path, action="delete")
            if path.is_dir():
                import shutil
                shutil.rmtree(path)
            else:
                path.unlink()
            log_server_file_action(request.user, "delete", path, "success", metadata={"backup": str(backup) if backup else ""})
            _phase38_messages.success(request, f"Deleted {path}. Backup: {backup or 'not available'}")
            return _phase38_redirect(f"{reverse('serverfiles:browser')}?path={parent}")
        except Exception as exc:
            log_server_file_action(request.user, "delete", path, "failed", str(exc))
            _phase38_messages.error(request, f"Delete failed: {exc}")
    return _phase38_render(request, "serverfiles/delete_confirm.html", {"path": path, "path_risk": risk})
# ---- End Phase 38.2 ----



def _phase51_filter_queryset(request, queryset):
    """Phase 51 helper: filter queryset for current user without changing admin access."""
    return resource_queryset_for_user(request.user, queryset)


def _phase51_get_object(request, queryset, **lookup):
    """Phase 51 helper: fetch an object through object-level access rules."""
    return get_resource_or_403(request.user, queryset, **lookup)


def _phase51_require_destructive(request, obj=None):
    """Phase 51 helper: protect destructive actions."""
    return ensure_destructive_access(request.user, obj)

