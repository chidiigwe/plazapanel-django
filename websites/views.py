# Phase 52: PHP version manager helpers available for website views.
# Phase 51: object-level access helpers imported for resource-view enforcement.
import json
from pathlib import Path
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from permissions.resource_access import resource_queryset_for_user, get_resource_or_403, ensure_object_access, ensure_destructive_access, ensure_server_file_access

from core.permissions import owned_object_or_404, owned_queryset
from server.command_runner import ProvisioningDisabled
from server.php_versions import get_php_info
from tasklog.models import ServerTask
from tasklog.services import create_task

from .forms import ComposerAppInstallForm, LaravelInstallForm, WebsiteFileCreateForm, WebsiteFileEditForm, WebsiteFileUploadForm, WebsiteForm, WebsiteZipDeployForm, WordPressInstallForm
from .models import Website
from .deployment import DeploymentError, deploy_zip_to_site
from .dns import build_dns_guidance
from .wordpress import WordPressInstallError, install_wordpress
from .laravel import LaravelInstallError, install_laravel_app
from .composer_app import ComposerInstallError, install_composer_app
from .file_manager import (
    FileManagerError,
    delete_site_file,
    get_php_readiness,
    list_site_files,
    read_site_file,
    upload_site_file,
    write_site_file,
)
from .provisioning import (
    delete_website_from_server,
    disable_website_on_server,
    enable_website_on_server,
    provision_website,
    regenerate_nginx_config,
    suspend_website_on_server,
    unsuspend_website_on_server,
)
from websites.php_versions import validate_php_version_or_error, installed_php_versions, php_fpm_socket
from websites.php_actions import apply_php_version_for_website
from websites.php_form_workflow import request_wants_save_and_apply, php_socket_status_for_website




def _is_admin_user(user):
    return user.is_staff or user.is_superuser


def _can_manage_files(user, website):
    return _is_admin_user(user) or (website.client_can_manage_files and website.created_by_id == user.id)


def _can_deploy(user, website):
    return _is_admin_user(user) or (website.client_can_deploy and website.created_by_id == user.id)


def _require_file_access(user, website):
    if not _can_manage_files(user, website):
        raise PermissionDenied('This website is managed by Website Plaza. File manager access is not enabled for this client account.')


def _require_deploy_access(user, website):
    if not _can_deploy(user, website):
        raise PermissionDenied('This website is managed by Website Plaza. ZIP deployment is not enabled for this client account.')

def _provisioning_context():
    return {
        'provisioning_enabled': settings.PLAZAPANEL_PROVISIONING_ENABLED,
        'web_root': settings.PLAZAPANEL_WEB_ROOT,
    }


def _record_report_task(*, title, task_type, command, request, report):
    task = create_task(
        title=title,
        task_type=task_type,
        command=command,
        created_by=request.user,
        status=ServerTask.Status.RUNNING,
    )
    task.mark_running()
    if report.ok:
        task.mark_success(output=report.output)
    else:
        task.mark_failed(output=report.output, error=report.error)
    return task


@login_required
def index(request):
    websites = owned_queryset(Website.objects.select_related('created_by'), request.user)
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    site_type = request.GET.get('site_type', '').strip()
    runtime = request.GET.get('runtime', '').strip()
    category = request.GET.get('category', '').strip()

    if query:
        websites = websites.filter(Q(domain__icontains=query) | Q(document_root__icontains=query) | Q(system_user__icontains=query) | Q(notes__icontains=query))
    if status == 'active':
        websites = websites.filter(is_active=True, is_suspended=False)
    elif status == 'disabled':
        websites = websites.filter(is_active=False, is_suspended=False)
    elif status == 'suspended':
        websites = websites.filter(is_suspended=True)
    elif status == 'provisioned':
        websites = websites.filter(is_provisioned=True)
    elif status == 'unprovisioned':
        websites = websites.filter(is_provisioned=False)
    if site_type in dict(Website.SiteType.choices):
        websites = websites.filter(site_type=site_type)
    if runtime in dict(Website.Runtime.choices):
        websites = websites.filter(runtime=runtime)
    if category in dict(Website.ClientSiteCategory.choices):
        websites = websites.filter(client_site_category=category)

    paginator = Paginator(websites, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    stats = {
        'total': websites.model.objects.count() if request.user.is_staff or request.user.is_superuser else Website.objects.filter(created_by=request.user).count(),
        'active': owned_queryset(Website.objects.filter(is_active=True, is_suspended=False), request.user).count(),
        'suspended': owned_queryset(Website.objects.filter(is_suspended=True), request.user).count(),
        'php': owned_queryset(Website.objects.filter(runtime=Website.Runtime.PHP), request.user).count(),
        'python': owned_queryset(Website.objects.filter(runtime=Website.Runtime.PYTHON), request.user).count(),
        'managed': owned_queryset(Website.objects.filter(managed_by_team=True), request.user).count(),
        'provisioned': owned_queryset(Website.objects.filter(is_provisioned=True), request.user).count(),
    }

    context = {
        'active_nav': 'websites',
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'site_type': site_type,
        'runtime': runtime,
        'category': category,
        'site_type_choices': Website.SiteType.choices,
        'runtime_choices': Website.Runtime.choices,
        'category_choices': Website.ClientSiteCategory.choices,
        'stats': stats,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/index.html', context)


@login_required
def create(request):
    if request.method == 'POST':
        form = WebsiteForm(request.POST)
        if form.is_valid():
            website = form.save(commit=False)
            website.created_by = request.user
            website.save()
            create_task(
                title=f'Create website record for {website.domain}',
                task_type=ServerTask.TaskType.CREATE_WEBSITE,
                command=f'phase7:create_website_record domain={website.domain} type={website.site_type}',
                created_by=request.user,
                status=ServerTask.Status.SUCCESS,
            ).mark_success(output='Website record created. Use the Provision on Server action to create files and Nginx config when provisioning is enabled.')
            messages.success(request, f'Website record for {website.domain} was created.')
            return redirect(website.get_absolute_url())
    else:
        form = WebsiteForm(initial={'site_type': Website.SiteType.STATIC, 'runtime': Website.Runtime.STATIC, 'app_template': Website.AppTemplate.PLAIN_STATIC, 'client_site_category': Website.ClientSiteCategory.BUSINESS, 'service_level': Website.ServiceLevel.MANAGED_STANDARD, 'managed_by_team': True, 'is_active': True})
    context = {
        'active_nav': 'websites',
        'form': form,
        'mode': 'create',
    }
    context.update(_provisioning_context())
    return render(request, 'websites/form.html', context)


@login_required
def detail(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'domain={website.domain}'), request.user)[:10]
    context = {
        'active_nav': 'websites',
        'website': website,
        'tasks': tasks,
        'php_readiness': get_php_readiness(),
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
        'can_manage_files': _can_manage_files(request.user, website),
        'can_deploy': _can_deploy(request.user, website),
        'can_install_wordpress': _is_admin_user(request.user) and website.php_enabled,
        'can_install_laravel': _is_admin_user(request.user) and website.php_enabled,
        'can_install_composer': _is_admin_user(request.user) and website.php_enabled,
        'dns_guidance': build_dns_guidance(website),
    }
    context.update(_provisioning_context())
    return render(request, 'websites/detail.html', context)


@login_required
def dns_guidance(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    context = {
        'active_nav': 'websites',
        'website': website,
        'guidance': build_dns_guidance(website),
    }
    context.update(_provisioning_context())
    return render(request, 'websites/dns.html', context)


@login_required
def edit(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        form = WebsiteForm(request.POST, instance=website)
        if form.is_valid():
            website = form.save()
            create_task(
                title=f'Update website record for {website.domain}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase7:update_website_record domain={website.domain}',
                created_by=request.user,
                status=ServerTask.Status.SUCCESS,
            ).mark_success(output='Website record updated. Re-provision the site to rewrite Nginx config if server details changed.')
            messages.success(request, f'Website record for {website.domain} was updated.')
            return redirect(website.get_absolute_url())
    else:
        form = WebsiteForm(instance=website)
    context = {
        'active_nav': 'websites',
        'form': form,
        'website': website,
        'mode': 'edit',
    }
    context.update(_provisioning_context())
    return render(request, 'websites/form.html', context)


@login_required
def provision(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if website.runtime == 'python' and website.app_template == 'django':
        return redirect('djangoapps:manage', pk=website.pk)
    if request.method != 'POST':
        return redirect(website.get_absolute_url())
    command = f'phase7:provision_website domain={website.domain} root={website.document_root}'
    try:
        report = provision_website(website)
    except ProvisioningDisabled as exc:
        task = create_task(
            title=f'Provision website on server for {website.domain}',
            task_type=ServerTask.TaskType.CREATE_WEBSITE,
            command=command,
            created_by=request.user,
            status=ServerTask.Status.FAILED,
        )
        task.mark_failed(error=str(exc))
        messages.error(request, str(exc))
    else:
        _record_report_task(title=f'Provision website on server for {website.domain}', task_type=ServerTask.TaskType.CREATE_WEBSITE, command=command, request=request, report=report)
        if report.ok:
            messages.success(request, f'{website.domain} was provisioned on the server.')
        else:
            messages.error(request, f'Provisioning failed for {website.domain}: {report.error}')
    return redirect(website.get_absolute_url())


@login_required
def regenerate_nginx(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if website.runtime == 'python' and website.app_template == 'django':
        return redirect('djangoapps:manage', pk=website.pk)
    if not _is_admin_user(request.user):
        raise PermissionDenied('Only Website Plaza staff can regenerate Nginx configuration.')
    if request.method != 'POST':
        return redirect(website.get_absolute_url())
    command = f'phase24_2:regenerate_nginx_config domain={website.domain} php_version={getattr(website, "php_version", "")}'
    try:
        report = regenerate_nginx_config(website)
    except ProvisioningDisabled as exc:
        task = create_task(
            title=f'Regenerate Nginx config for {website.domain}',
            task_type=ServerTask.TaskType.OTHER,
            command=command,
            created_by=request.user,
            status=ServerTask.Status.FAILED,
        )
        task.mark_failed(error=str(exc))
        messages.error(request, str(exc))
    else:
        _record_report_task(
            title=f'Regenerate Nginx config for {website.domain}',
            task_type=ServerTask.TaskType.OTHER,
            command=command,
            request=request,
            report=report,
        )
        if report.ok:
            messages.success(request, f'Nginx config was regenerated for {website.domain}.')
        else:
            messages.error(request, f'Nginx regeneration failed for {website.domain}: {report.error}')
    return redirect(website.get_absolute_url())


@login_required
def toggle_active(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(website.get_absolute_url())

    if website.is_provisioned:
        if website.is_active:
            command = f'phase7:disable_website_on_server domain={website.domain}'
            action_title = f'Disable website on server for {website.domain}'
            task_type = ServerTask.TaskType.DISABLE_WEBSITE
            try:
                report = disable_website_on_server(website)
            except ProvisioningDisabled as exc:
                report = None
                create_task(title=action_title, task_type=task_type, command=command, created_by=request.user, status=ServerTask.Status.FAILED).mark_failed(error=str(exc))
                messages.error(request, str(exc))
            if report is not None:
                _record_report_task(title=action_title, task_type=task_type, command=command, request=request, report=report)
                messages.success(request, f'{website.domain} was disabled on the server.' if report.ok else f'Disable failed: {report.error}')
        else:
            command = f'phase7:enable_website_on_server domain={website.domain}'
            action_title = f'Enable website on server for {website.domain}'
            try:
                report = enable_website_on_server(website)
            except ProvisioningDisabled as exc:
                report = None
                create_task(title=action_title, task_type=ServerTask.TaskType.CREATE_WEBSITE, command=command, created_by=request.user, status=ServerTask.Status.FAILED).mark_failed(error=str(exc))
                messages.error(request, str(exc))
            if report is not None:
                _record_report_task(title=action_title, task_type=ServerTask.TaskType.CREATE_WEBSITE, command=command, request=request, report=report)
                messages.success(request, f'{website.domain} was enabled on the server.' if report.ok else f'Enable failed: {report.error}')
    else:
        website.is_active = not website.is_active
        if website.is_active:
            website.is_suspended = False
        website.save()
        task_type = ServerTask.TaskType.DISABLE_WEBSITE if not website.is_active else ServerTask.TaskType.OTHER
        create_task(
            title=f'{"Enable" if website.is_active else "Disable"} website record for {website.domain}',
            task_type=task_type,
            command=f'phase7:toggle_website_record domain={website.domain} active={website.is_active}',
            created_by=request.user,
            status=ServerTask.Status.SUCCESS,
        ).mark_success(output='Website record status changed only because this site has not been provisioned yet.')
        messages.success(request, f'{website.domain} record is now {website.status_label.lower()}.')
    return redirect(website.get_absolute_url())


@login_required
def suspend(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(website.get_absolute_url())

    if website.is_provisioned:
        if website.is_suspended:
            command = f'phase28:unsuspend_website_on_server domain={website.domain}'
            title = f'Unsuspend website on server for {website.domain}'
            try:
                report = unsuspend_website_on_server(website)
            except ProvisioningDisabled as exc:
                report = None
                create_task(title=title, task_type=ServerTask.TaskType.SUSPEND_WEBSITE, command=command, created_by=request.user, status=ServerTask.Status.FAILED).mark_failed(error=str(exc))
                messages.error(request, str(exc))
            if report is not None:
                _record_report_task(title=title, task_type=ServerTask.TaskType.SUSPEND_WEBSITE, command=command, request=request, report=report)
                messages.success(request, f'{website.domain} was unsuspended.' if report.ok else f'Unsuspend failed: {report.error}')
        else:
            command = f'phase28:suspend_website_on_server domain={website.domain}'
            title = f'Suspend website on server for {website.domain}'
            try:
                report = suspend_website_on_server(website)
            except ProvisioningDisabled as exc:
                report = None
                create_task(title=title, task_type=ServerTask.TaskType.SUSPEND_WEBSITE, command=command, created_by=request.user, status=ServerTask.Status.FAILED).mark_failed(error=str(exc))
                messages.error(request, str(exc))
            if report is not None:
                _record_report_task(title=title, task_type=ServerTask.TaskType.SUSPEND_WEBSITE, command=command, request=request, report=report)
                messages.success(request, f'{website.domain} was suspended.' if report.ok else f'Suspend failed: {report.error}')
    else:
        website.is_suspended = not website.is_suspended
        website.is_active = not website.is_suspended
        website.save()
        create_task(
            title=f'{"Suspend" if website.is_suspended else "Unsuspend"} website record for {website.domain}',
            task_type=ServerTask.TaskType.SUSPEND_WEBSITE,
            command=f'phase7:toggle_website_record_suspension domain={website.domain} suspended={website.is_suspended}',
            created_by=request.user,
            status=ServerTask.Status.SUCCESS,
        ).mark_success(output='Website suspension flag changed only because this site has not been provisioned yet.')
        messages.success(request, f'{website.domain} is now {website.status_label.lower()}.')
    return redirect(website.get_absolute_url())


@login_required
def delete_server_files(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(website.get_absolute_url())
    remove_files = request.POST.get('remove_files') == 'yes'
    command = f'phase7:delete_website_from_server domain={website.domain} remove_files={remove_files}'
    try:
        report = delete_website_from_server(website, remove_files=remove_files)
    except ProvisioningDisabled as exc:
        report = None
        create_task(title=f'Remove server config/files for {website.domain}', task_type=ServerTask.TaskType.DELETE_WEBSITE, command=command, created_by=request.user, status=ServerTask.Status.FAILED).mark_failed(error=str(exc))
        messages.error(request, str(exc))
    if report is not None:
        _record_report_task(title=f'Remove server config/files for {website.domain}', task_type=ServerTask.TaskType.DELETE_WEBSITE, command=command, request=request, report=report)
        messages.success(request, f'Server config/files action completed for {website.domain}.' if report.ok else f'Server cleanup failed: {report.error}')
    return redirect(website.get_absolute_url())


@login_required
def delete(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    apps_base = Path('/srv/plazapanel-apps') / f'site-{website.pk}'
    full_teardown = (
        (website.runtime == Website.Runtime.PYTHON and website.app_template == Website.AppTemplate.DJANGO)
        or apps_base.is_dir()
        or website.django_deployments.exists()
    )
    if request.method == 'POST':
        domain = website.domain
        if request.POST.get('confirm_domain', '').strip() != domain:
            messages.error(request, 'Deletion was not confirmed: type the exact domain name to confirm.')
            return redirect('websites:delete', pk=pk)
        if full_teardown:
            payload = {'pk': website.pk, 'domain': domain, 'requested_by': request.user.username}
            (Path(settings.PLAZAPANEL_DJANGO_QUEUE) / f'teardown-{website.pk}.json').write_text(json.dumps(payload))
            create_task(
                title=f'Delete website and server artefacts for {domain}',
                task_type=ServerTask.TaskType.DELETE_WEBSITE,
                command=f'djangoapps:teardown_website domain={domain}',
                created_by=request.user,
                status=ServerTask.Status.SUCCESS,
            ).mark_success(output='Full teardown queued with the deployment worker: app service and unit, Nginx vhost, site files (releases, staging, shared data, saved virtual environments), the per-site Linux user and the panel records will be removed.')
            messages.success(request, f'Full deletion of {domain} is queued. The worker removes the service, files, user and records within about a minute.')
            from djangoapps.views import nudge_worker
            nudge_worker()
            return redirect('websites:index')
        website.delete()
        create_task(
            title=f'Delete website record for {domain}',
            task_type=ServerTask.TaskType.DELETE_WEBSITE,
            command=f'phase7:delete_website_record domain={domain}',
            created_by=request.user,
            status=ServerTask.Status.SUCCESS,
        ).mark_success(output='Website record deleted from PlazaPanel. Server files/configs are not removed by this record-only delete action.')
        messages.success(request, f'Website record for {domain} was deleted. Server files were not removed by this action.')
        return redirect('websites:index')
    context = {
        'active_nav': 'websites',
        'website': website,
        'full_teardown': full_teardown,
        'apps_base': str(apps_base),
        'app_user': f'ppapp{website.pk}',
        'app_service': f'plazapanel-app-{website.pk}',
    }
    context.update(_provisioning_context())
    return render(request, 'websites/confirm_delete.html', context)


@login_required
def files(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    _require_file_access(request.user, website)
    try:
        file_items, root_exists = list_site_files(website)
        manager_error = ''
    except FileManagerError as exc:
        file_items, root_exists = [], False
        manager_error = str(exc)
    context = {
        'active_nav': 'websites',
        'website': website,
        'file_items': file_items,
        'root_exists': root_exists,
        'manager_error': manager_error,
        'upload_form': WebsiteFileUploadForm(),
        'php_readiness': get_php_readiness(),
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/files.html', context)


@login_required
def file_upload(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    _require_file_access(request.user, website)
    if request.method != 'POST':
        return redirect('websites:files', pk=website.pk)
    form = WebsiteFileUploadForm(request.POST, request.FILES)
    if form.is_valid():
        try:
            target = upload_site_file(website, form.cleaned_data['uploaded_file'], form.cleaned_data.get('destination_path') or None)
        except FileManagerError as exc:
            create_task(
                title=f'Upload website file for {website.domain}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase19:upload_file domain={website.domain}',
                created_by=request.user,
                status=ServerTask.Status.FAILED,
            ).mark_failed(error=str(exc))
            messages.error(request, str(exc))
        else:
            relative = target.relative_to(website.document_root).as_posix()
            create_task(
                title=f'Upload website file for {website.domain}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase19:upload_file domain={website.domain} path={relative}',
                created_by=request.user,
                status=ServerTask.Status.SUCCESS,
            ).mark_success(output=f'Uploaded {relative}.')
            messages.success(request, f'Uploaded {relative}.')
    else:
        messages.error(request, 'Upload failed. Check the selected file and destination path.')
    return redirect('websites:files', pk=website.pk)


@login_required
def file_create(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    _require_file_access(request.user, website)
    if request.method == 'POST':
        form = WebsiteFileCreateForm(request.POST)
        if form.is_valid():
            relative = form.cleaned_data['path']
            try:
                target = write_site_file(website, relative, form.cleaned_data.get('content') or '', create=True)
            except FileManagerError as exc:
                create_task(
                    title=f'Create website file for {website.domain}',
                    task_type=ServerTask.TaskType.OTHER,
                    command=f'phase19:create_file domain={website.domain} path={relative}',
                    created_by=request.user,
                    status=ServerTask.Status.FAILED,
                ).mark_failed(error=str(exc))
                messages.error(request, str(exc))
            else:
                rel = target.relative_to(website.document_root).as_posix()
                create_task(
                    title=f'Create website file for {website.domain}',
                    task_type=ServerTask.TaskType.OTHER,
                    command=f'phase19:create_file domain={website.domain} path={rel}',
                    created_by=request.user,
                    status=ServerTask.Status.SUCCESS,
                ).mark_success(output=f'Created {rel}.')
                messages.success(request, f'Created {rel}.')
                return redirect('websites:files', pk=website.pk)
    else:
        form = WebsiteFileCreateForm()
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'mode': 'create',
        'file_path': '',
    }
    context.update(_provisioning_context())
    return render(request, 'websites/file_form.html', context)


@login_required
def file_edit(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    _require_file_access(request.user, website)
    relative = request.GET.get('path') or request.POST.get('path') or ''
    if not relative:
        raise Http404('File path required')
    if request.method == 'POST':
        form = WebsiteFileEditForm(request.POST)
        if form.is_valid():
            try:
                target = write_site_file(website, form.cleaned_data['path'], form.cleaned_data.get('content') or '', create=False)
            except FileManagerError as exc:
                create_task(
                    title=f'Edit website file for {website.domain}',
                    task_type=ServerTask.TaskType.OTHER,
                    command=f'phase19:edit_file domain={website.domain} path={relative}',
                    created_by=request.user,
                    status=ServerTask.Status.FAILED,
                ).mark_failed(error=str(exc))
                messages.error(request, str(exc))
            else:
                rel = target.relative_to(website.document_root).as_posix()
                create_task(
                    title=f'Edit website file for {website.domain}',
                    task_type=ServerTask.TaskType.OTHER,
                    command=f'phase19:edit_file domain={website.domain} path={rel}',
                    created_by=request.user,
                    status=ServerTask.Status.SUCCESS,
                ).mark_success(output=f'Updated {rel}.')
                messages.success(request, f'Updated {rel}.')
                return redirect('websites:files', pk=website.pk)
    else:
        try:
            content, target = read_site_file(website, relative)
        except FileManagerError as exc:
            messages.error(request, str(exc))
            return redirect('websites:files', pk=website.pk)
        form = WebsiteFileEditForm(initial={'path': target.relative_to(website.document_root).as_posix(), 'content': content})
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'mode': 'edit',
        'file_path': relative,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/file_form.html', context)


@login_required
def file_delete(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    _require_file_access(request.user, website)
    relative = request.GET.get('path') or request.POST.get('path') or ''
    if not relative:
        raise Http404('File path required')
    if request.method == 'POST':
        try:
            target = delete_site_file(website, relative)
        except FileManagerError as exc:
            create_task(
                title=f'Delete website file for {website.domain}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase19:delete_file domain={website.domain} path={relative}',
                created_by=request.user,
                status=ServerTask.Status.FAILED,
            ).mark_failed(error=str(exc))
            messages.error(request, str(exc))
        else:
            create_task(
                title=f'Delete website file for {website.domain}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase19:delete_file domain={website.domain} path={relative}',
                created_by=request.user,
                status=ServerTask.Status.SUCCESS,
            ).mark_success(output=f'Deleted {relative}.')
            messages.success(request, f'Deleted {relative}.')
        return redirect('websites:files', pk=website.pk)
    context = {
        'active_nav': 'websites',
        'website': website,
        'file_path': relative,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/file_delete.html', context)


@login_required
def deploy(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    if website.runtime == 'python' and website.app_template == 'django':
        return redirect('djangoapps:manage', pk=website.pk)
    _require_deploy_access(request.user, website)
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': WebsiteZipDeployForm(initial={'backup_before_deploy': True}),
        'php_readiness': get_php_readiness(),
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/deploy.html', context)


@login_required
def deploy_zip(request, pk):
    website = owned_object_or_404(Website.objects.all(), request.user, pk=pk)
    if website.runtime == 'python' and website.app_template == 'django':
        return redirect('djangoapps:manage', pk=website.pk)
    _require_deploy_access(request.user, website)
    if request.method != 'POST':
        return redirect('websites:deploy', pk=website.pk)
    form = WebsiteZipDeployForm(request.POST, request.FILES)
    command = f'phase20:deploy_zip domain={website.domain}'
    if not form.is_valid():
        create_task(
            title=f'Deploy ZIP package for {website.domain}',
            task_type=ServerTask.TaskType.OTHER,
            command=command,
            created_by=request.user,
            status=ServerTask.Status.FAILED,
        ).mark_failed(error='Deployment form validation failed.')
        messages.error(request, 'Deployment failed. Check the selected ZIP package and options.')
        return redirect('websites:deploy', pk=website.pk)
    task = create_task(
        title=f'Deploy ZIP package for {website.domain}',
        task_type=ServerTask.TaskType.OTHER,
        command=f'{command} replace_existing={form.cleaned_data["replace_existing"]} backup_before_deploy={form.cleaned_data["backup_before_deploy"]}',
        created_by=request.user,
        status=ServerTask.Status.RUNNING,
    )
    task.mark_running()
    try:
        report = deploy_zip_to_site(
            website,
            form.cleaned_data['package'],
            replace_existing=form.cleaned_data['replace_existing'],
            backup_before_deploy=form.cleaned_data['backup_before_deploy'],
        )
    except DeploymentError as exc:
        task.mark_failed(error=str(exc))
        messages.error(request, f'Deployment failed: {exc}')
        return redirect('websites:deploy', pk=website.pk)
    task.mark_success(output=report.output)
    messages.success(request, f'Deployed {report.files_deployed} file(s) to {website.domain}.')
    return redirect('websites:files', pk=website.pk)


@login_required
def wordpress_install(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    if not _is_admin_user(request.user):
        raise PermissionDenied('WordPress managed installation is available to Website Plaza staff only.')
    if request.method == 'POST':
        form = WordPressInstallForm(request.POST, website=website)
        if form.is_valid():
            try:
                task = install_wordpress(
                    website=website,
                    database=form.cleaned_data['database'],
                    replace_existing=form.cleaned_data['replace_existing'],
                    backup_before_install=form.cleaned_data['backup_before_install'],
                    table_prefix=form.cleaned_data['table_prefix'],
                    created_by=request.user,
                )
            except (WordPressInstallError, ProvisioningDisabled) as exc:
                messages.error(request, f'WordPress installation failed: {exc}')
            else:
                messages.success(request, f'WordPress files were installed for {website.domain}. Complete setup in the browser.')
                return redirect(task.get_absolute_url())
    else:
        form = WordPressInstallForm(website=website, initial={'backup_before_install': True, 'table_prefix': 'wp_'})
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'domain={website.domain}'), request.user)[:10]
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'tasks': tasks,
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/wordpress_install.html', context)


@login_required
def laravel_install(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    if not _is_admin_user(request.user):
        raise PermissionDenied('Laravel/Composer managed installation is available to Website Plaza staff only.')
    if request.method == 'POST':
        form = LaravelInstallForm(request.POST, request.FILES, website=website)
        if form.is_valid():
            try:
                task = install_laravel_app(
                    website=website,
                    package_file=form.cleaned_data['package'],
                    database=form.cleaned_data.get('database'),
                    replace_existing=form.cleaned_data['replace_existing'],
                    backup_before_install=form.cleaned_data['backup_before_install'],
                    run_composer=form.cleaned_data['run_composer'],
                    run_migrations=form.cleaned_data['run_migrations'],
                    app_name=form.cleaned_data.get('app_name') or website.domain,
                    app_env=form.cleaned_data.get('app_env') or 'production',
                    app_debug=form.cleaned_data.get('app_debug'),
                    created_by=request.user,
                )
            except (LaravelInstallError, ProvisioningDisabled) as exc:
                messages.error(request, f'Laravel installation failed: {exc}')
            else:
                messages.success(request, f'Laravel/Composer app was installed for {website.domain}.')
                return redirect(task.get_absolute_url())
    else:
        form = LaravelInstallForm(website=website, initial={'backup_before_install': True, 'run_composer': True, 'app_env': 'production', 'app_name': website.domain})
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'domain={website.domain}'), request.user)[:10]
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'tasks': tasks,
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/laravel_install.html', context)


@login_required
def composer_install(request, pk):
    website = owned_object_or_404(Website.objects.select_related('created_by'), request.user, pk=pk)
    if not _is_admin_user(request.user):
        raise PermissionDenied('Generic Composer/PHP app installation is available to Website Plaza staff only.')
    if request.method == 'POST':
        form = ComposerAppInstallForm(request.POST, request.FILES, website=website)
        if form.is_valid():
            try:
                task = install_composer_app(
                    website=website,
                    package_file=form.cleaned_data['package'],
                    database=form.cleaned_data.get('database'),
                    web_root=form.cleaned_data.get('web_root') or 'public',
                    replace_existing=form.cleaned_data['replace_existing'],
                    backup_before_install=form.cleaned_data['backup_before_install'],
                    run_composer=form.cleaned_data['run_composer'],
                    app_name=form.cleaned_data.get('app_name') or website.domain,
                    app_env=form.cleaned_data.get('app_env') or 'production',
                    app_debug=form.cleaned_data.get('app_debug'),
                    writable_paths=form.cleaned_data.get('writable_paths') or '',
                    created_by=request.user,
                )
            except (ComposerInstallError, ProvisioningDisabled) as exc:
                messages.error(request, f'Composer app installation failed: {exc}')
            else:
                messages.success(request, f'Generic Composer/PHP app was installed for {website.domain}.')
                return redirect(task.get_absolute_url())
    else:
        form = ComposerAppInstallForm(website=website, initial={'backup_before_install': True, 'run_composer': True, 'app_env': 'production', 'app_name': website.domain, 'web_root': 'public'})
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'domain={website.domain}'), request.user)[:10]
    context = {
        'active_nav': 'websites',
        'website': website,
        'form': form,
        'tasks': tasks,
        'selected_php_info': get_php_info(website.php_version) if website.php_enabled else None,
    }
    context.update(_provisioning_context())
    return render(request, 'websites/composer_install.html', context)



def django_deployment_plan(request, pk):
    """Phase 37.3A: read-only Django/Python deployment plan preview."""
    from django.conf import settings
    from django.shortcuts import get_object_or_404, render
    from .models import Website

    website = get_object_or_404(Website, pk=pk)

    def val(name, default=""):
        return getattr(website, name, default) or default

    combined = " ".join([
        str(val("runtime")),
        str(val("app_template")),
        str(val("site_type")),
        str(val("django_project_name")),
    ]).lower()
    is_django_python = any(key in combined for key in ["python", "django", "flask", "fastapi"])

    target_container = getattr(settings, "PLAZAPANEL_DJANGO_TARGET_CONTAINER", "django-pg01")
    app_root = val("app_root") or f"/home/{website.system_user}/apps/{website.domain}"
    source_path = val("source_path") or f"{app_root}/source"
    venv_path = val("venv_path") or f"{app_root}/env"
    requirements_path = val("requirements_path") or f"{source_path}/requirements.txt"
    env_file_path = val("env_file_path") or f"{app_root}/.env"
    static_root = val("static_root") or f"{app_root}/staticfiles"
    media_root = val("media_root") or f"{app_root}/media"
    gunicorn_service = val("gunicorn_service_name") or website.domain
    gunicorn_socket = val("gunicorn_socket_path") or f"/run/gunicorn/{website.domain}.sock"
    django_module = val("django_project_module") or "core"
    wsgi_module = val("django_wsgi_module") or f"{django_module}.wsgi:application"
    settings_module = val("django_settings_module") or f"{django_module}.settings"
    pg_host = val("postgresql_database_host") or "10.42.0.30"
    pg_name = val("postgresql_database_name")
    pg_user = val("postgresql_database_user")

    target_items = [
        {"label": "Target container", "value": target_container},
        {"label": "Domain", "value": website.domain},
        {"label": "System user", "value": website.system_user},
        {"label": "App root", "value": app_root},
        {"label": "Source path", "value": source_path},
        {"label": "Virtualenv", "value": venv_path},
        {"label": "WSGI module", "value": wsgi_module},
        {"label": "Settings module", "value": settings_module},
        {"label": "PostgreSQL host", "value": pg_host},
        {"label": "PostgreSQL database", "value": pg_name},
        {"label": "PostgreSQL user", "value": pg_user},
        {"label": "Gunicorn service", "value": gunicorn_service},
    ]

    steps = [
        {"title": "Create Linux user and directories", "description": "Prepare the hosting account structure in django-pg01.", "mode": "Preview", "commands": [f"lxc exec {target_container} -- adduser --disabled-password --gecos '' {website.system_user}", f"lxc exec {target_container} -- mkdir -p {source_path} {static_root} {media_root} {app_root}/logs {app_root}/backups"]},
        {"title": "Create Python virtual environment", "description": "Create an isolated Python environment for this Django project.", "mode": "Preview", "commands": [f"lxc exec {target_container} -- python3 -m venv {venv_path}", f"lxc exec {target_container} -- {venv_path}/bin/pip install -r {requirements_path}"]},
        {"title": "Create PostgreSQL database and user", "description": "Create database credentials for the Django site. Password generation will be added in executor phase.", "mode": "Preview", "commands": [f"lxc exec {target_container} -- sudo -u postgres createuser {pg_user}", f"lxc exec {target_container} -- sudo -u postgres createdb -O {pg_user} {pg_name}"]},
        {"title": "Write environment file", "description": "Generate a .env file with Django, database, host, static, and media settings.", "mode": "Preview", "commands": [f"write {env_file_path}"]},
        {"title": "Generate Gunicorn systemd service", "description": "Create a systemd service running the Django WSGI application.", "mode": "Preview", "commands": [f"write /etc/systemd/system/{gunicorn_service}.service", f"ExecStart={venv_path}/bin/gunicorn {wsgi_module} --bind unix:{gunicorn_socket}"]},
        {"title": "Generate Nginx reverse proxy", "description": "Create Nginx server block serving static/media and proxying app traffic to Gunicorn.", "mode": "Preview", "commands": [f"write /etc/nginx/sites-available/plazapanel-{website.domain}.conf", f"ln -s /etc/nginx/sites-available/plazapanel-{website.domain}.conf /etc/nginx/sites-enabled/plazapanel-{website.domain}.conf"]},
        {"title": "Run Django operations", "description": "Apply migrations and collect static files after code and .env are in place.", "mode": "Preview", "commands": [f"lxc exec {target_container} -- {venv_path}/bin/python {source_path}/manage.py migrate", f"lxc exec {target_container} -- {venv_path}/bin/python {source_path}/manage.py collectstatic --noinput"]},
        {"title": "Restart and verify", "description": "Reload systemd, restart app, test Nginx, and record task log results.", "mode": "Preview", "commands": [f"lxc exec {target_container} -- systemctl daemon-reload", f"lxc exec {target_container} -- systemctl restart {gunicorn_service}", f"lxc exec {target_container} -- nginx -t"]},
    ]

    required = {
        "Django project module": django_module,
        "WSGI module": wsgi_module,
        "Source path": source_path,
        "Virtualenv path": venv_path,
        "Requirements path": requirements_path,
        "PostgreSQL database name": pg_name,
        "PostgreSQL database user": pg_user,
        "Gunicorn service name": gunicorn_service,
    }
    missing_fields = [label for label, value in required.items() if not value]

    generated_files = [
        {"label": ".env", "path": env_file_path},
        {"label": "Gunicorn systemd service", "path": f"/etc/systemd/system/{gunicorn_service}.service"},
        {"label": "Nginx site config", "path": f"/etc/nginx/sites-available/plazapanel-{website.domain}.conf"},
    ]

    return render(request, "websites/django_plan.html", {
        "website": website,
        "is_django_python": is_django_python,
        "target_items": target_items,
        "steps": steps,
        "missing_fields": missing_fields,
        "generated_files": generated_files,
    })



def _phase51_filter_queryset(request, queryset):
    """Phase 51 helper: filter queryset for current user without changing admin access."""
    return resource_queryset_for_user(request.user, queryset)


def _phase51_get_object(request, queryset, **lookup):
    """Phase 51 helper: fetch an object through object-level access rules."""
    return get_resource_or_403(request.user, queryset, **lookup)


def _phase51_require_destructive(request, obj=None):
    """Phase 51 helper: protect destructive actions."""
    return ensure_destructive_access(request.user, obj)



@login_required
def apply_php_version_view(request, pk):
    website = get_object_or_404(Website, pk=pk)
    if not request.user.is_staff and not request.user.is_superuser:
        raise PermissionDenied('Only staff can apply PHP version changes.')
    if request.method != 'POST':
        messages.warning(request, 'Use the button to apply PHP version changes.')
        return redirect('websites:detail', pk=website.pk)
    ok, result = apply_php_version_for_website(website, user=request.user, dry_run=False)
    if ok:
        messages.success(request, f"PHP version applied for {website.domain}: {result.get('message', '')}")
    else:
        messages.error(request, f"Could not apply PHP version for {website.domain}: {result.get('message', '')}")
    return redirect('websites:detail', pk=website.pk)
