# Phase 51: object-level access helpers imported for resource-view enforcement.
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from permissions.resource_access import resource_queryset_for_user, get_resource_or_403, ensure_object_access, ensure_destructive_access, ensure_server_file_access

from core.permissions import database_object_or_404, database_queryset, owned_queryset, user_is_panel_admin
from tasklog.models import ServerTask
from tasklog.services import create_task
from websites.models import Website

from .forms import DatabaseAccountForm, DatabasePasswordResetForm
from .models import DatabaseAccount, generate_secure_password
from .provisioning import deprovision_database, provision_database, reset_database_password, test_database_connection


def _task_success(*, title, command, request, task_type=ServerTask.TaskType.CREATE_DATABASE, output=''):
    task = create_task(
        title=title,
        task_type=task_type,
        command=command,
        created_by=request.user,
        status=ServerTask.Status.SUCCESS,
    )
    task.mark_success(output=output or 'Database record action completed. No MariaDB command was executed in Phase 8.')
    return task



def _admin_required(request, message='This database credential action is available to Website Plaza staff only.'):
    if user_is_panel_admin(request.user):
        return True
    messages.error(request, message)
    return False


def _credential_text(database: DatabaseAccount) -> str:
    password = database.get_password()
    website = database.website.domain if database.website else 'Unassigned'
    return "\n".join([
        'PlazaPanel database credentials',
        '================================',
        f'Website: {website}',
        f'Host: {database.database_host}',
        f'Database: {database.database_name}',
        f'User: {database.database_user}',
        f'Password: {password or "[not stored]"}',
        '',
        'Security note: keep this file private. Delete it after transferring credentials securely.',
    ])


@login_required
def index(request):
    databases = database_queryset(DatabaseAccount.objects.select_related('website', 'created_by'), request.user)
    query = request.GET.get('q', '').strip()
    status = request.GET.get('status', '').strip()
    website_id = request.GET.get('website', '').strip()

    if query:
        databases = databases.filter(
            Q(database_name__icontains=query)
            | Q(database_user__icontains=query)
            | Q(database_host__icontains=query)
            | Q(website__domain__icontains=query)
        )
    if status == 'active':
        databases = databases.filter(is_active=True)
    elif status == 'disabled':
        databases = databases.filter(is_active=False)
    elif status == 'provisioned':
        databases = databases.filter(is_provisioned=True)
    elif status == 'record_only':
        databases = databases.filter(is_provisioned=False)
    if website_id.isdigit():
        databases = databases.filter(website_id=int(website_id))

    paginator = Paginator(databases, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    stats = {
        'total': database_queryset(DatabaseAccount.objects.all(), request.user).count(),
        'active': database_queryset(DatabaseAccount.objects.filter(is_active=True), request.user).count(),
        'provisioned': database_queryset(DatabaseAccount.objects.filter(is_provisioned=True), request.user).count(),
        'record_only': database_queryset(DatabaseAccount.objects.filter(is_provisioned=False), request.user).count(),
    }

    context = {
        'active_nav': 'databases',
        'page_obj': page_obj,
        'query': query,
        'status': status,
        'website_id': website_id,
        'websites': owned_queryset(Website.objects.order_by('domain'), request.user),
        'stats': stats,
    }
    return render(request, 'databases/index.html', context)


@login_required
def create(request):
    generated_password = ''
    if request.method == 'POST':
        form = DatabaseAccountForm(request.POST, user=request.user)
        if form.is_valid():
            account = form.save(commit=False)
            account.created_by = request.user

            if not account.database_name or not account.database_user:
                generated = DatabaseAccount.generate_credentials(account.website)
                if not account.database_name:
                    account.database_name = generated.database_name
                if not account.database_user:
                    account.database_user = generated.database_user
                generated_password = generated.password

            if form.cleaned_data.get('generate_password'):
                raw_password = generated_password or DatabaseAccount.generate_credentials(account.website).password
            else:
                raw_password = form.cleaned_data.get('raw_password')
            generated_password = account.set_password(raw_password)
            account.save()

            _task_success(
                title=f'Create database record for {account.database_name}',
                command=f'phase9:create_database_record database={account.database_name} user={account.database_user} website={account.website.domain if account.website else "unassigned"}',
                request=request,
                output='Database credential record created. Use the Provision in MariaDB action when running inside a safe test VPS/container.',
            )
            messages.success(request, f'Database record {account.database_name} was created. Save the generated password now.')
            return render(request, 'databases/detail.html', {
                'active_nav': 'databases',
                'database': account,
                'generated_password': generated_password,
                'tasks': owned_queryset(ServerTask.objects.filter(command__icontains=f'database={account.database_name}'), request.user)[:10],
                'just_created': True,
                'password_reset_form': DatabasePasswordResetForm(),
                'can_manage_credentials': user_is_panel_admin(request.user),
            })
    else:
        initial = {'database_host': 'localhost', 'is_active': True}
        website_pk = request.GET.get('website')
        if website_pk and website_pk.isdigit():
            initial['website'] = int(website_pk)
        form = DatabaseAccountForm(initial=initial, user=request.user)

    return render(request, 'databases/form.html', {
        'active_nav': 'databases',
        'form': form,
        'mode': 'create',
    })


@login_required
def detail(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.select_related('website', 'created_by'), request.user, pk=pk)
    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'database={database.database_name}'), request.user)[:10]
    return render(request, 'databases/detail.html', {
        'active_nav': 'databases',
        'database': database,
        'tasks': tasks,
        'generated_password': '',
        'just_created': False,
        'password_reset_form': DatabasePasswordResetForm(),
        'can_manage_credentials': user_is_panel_admin(request.user),
    })


@login_required
def edit(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        form = DatabaseAccountForm(request.POST, instance=database, user=request.user)
        if form.is_valid():
            database = form.save(commit=False)
            new_password = ''
            if form.cleaned_data.get('generate_password'):
                raw = form.cleaned_data.get('raw_password') or DatabaseAccount.generate_credentials(database.website).password
                new_password = database.set_password(raw)
            database.save()
            _task_success(
                title=f'Update database record for {database.database_name}',
                task_type=ServerTask.TaskType.OTHER,
                command=f'phase9:update_database_record database={database.database_name} user={database.database_user}',
                request=request,
                output='Database record updated. No MariaDB command was executed by the edit action.',
            )
            messages.success(request, f'Database record {database.database_name} was updated.')
            if new_password:
                messages.warning(request, 'Password was replaced. Save the new password now.')
                return render(request, 'databases/detail.html', {
                    'active_nav': 'databases',
                    'database': database,
                    'generated_password': new_password,
                    'tasks': owned_queryset(ServerTask.objects.filter(command__icontains=f'database={database.database_name}'), request.user)[:10],
                    'just_created': False,
                    'password_reset_form': DatabasePasswordResetForm(),
                    'can_manage_credentials': user_is_panel_admin(request.user),
                })
            return redirect(database.get_absolute_url())
    else:
        form = DatabaseAccountForm(instance=database, initial={'generate_password': False}, user=request.user)

    return render(request, 'databases/form.html', {
        'active_nav': 'databases',
        'form': form,
        'database': database,
        'mode': 'edit',
    })


@login_required
def delete(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.all(), request.user, pk=pk)
    if request.method == 'POST':
        name = database.database_name
        user = database.database_user
        database.delete()
        _task_success(
            title=f'Delete database record for {name}',
            task_type=ServerTask.TaskType.DELETE_DATABASE,
            command=f'phase9:delete_database_record database={name} user={user}',
            request=request,
            output='Database record deleted from PlazaPanel. Use Delete from MariaDB before deleting the record if a real database exists.',
        )
        messages.success(request, f'Database record {name} was deleted.')
        return redirect('databases:index')
    return render(request, 'databases/confirm_delete.html', {
        'active_nav': 'databases',
        'database': database,
    })


@login_required
def provision(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.all(), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(database.get_absolute_url())
    try:
        task = provision_database(database, created_by=request.user)
    except Exception as exc:
        messages.error(request, f'MariaDB provisioning did not complete: {exc}')
    else:
        if task.status == ServerTask.Status.SUCCESS:
            messages.success(request, f'{database.database_name} was provisioned in MariaDB.')
        else:
            messages.warning(request, f'Provisioning task ended with status: {task.get_status_display()}')
    return redirect(database.get_absolute_url())


@login_required
def deprovision(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.all(), request.user, pk=pk)
    if request.method != 'POST':
        return redirect(database.get_absolute_url())
    drop_user = request.POST.get('drop_user') == 'on'
    try:
        task = deprovision_database(database, created_by=request.user, drop_user=drop_user)
    except Exception as exc:
        messages.error(request, f'MariaDB deletion did not complete: {exc}')
    else:
        if task.status == ServerTask.Status.SUCCESS:
            messages.success(request, f'{database.database_name} was removed from MariaDB.')
        else:
            messages.warning(request, f'Deletion task ended with status: {task.get_status_display()}')
    return redirect(database.get_absolute_url())



@login_required
def reset_password(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.select_related('website', 'created_by'), request.user, pk=pk)
    if not _admin_required(request):
        return redirect(database.get_absolute_url())
    if request.method != 'POST':
        return redirect(database.get_absolute_url())

    form = DatabasePasswordResetForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect(database.get_absolute_url())

    new_password = generate_secure_password() if form.cleaned_data.get('generate_password') else form.cleaned_data.get('raw_password')
    try:
        task = reset_database_password(database, new_password=new_password, created_by=request.user)
    except Exception as exc:
        messages.error(request, f'Database password reset did not complete: {exc}')
        return redirect(database.get_absolute_url())

    database.refresh_from_db()
    if task.status == ServerTask.Status.SUCCESS:
        messages.success(request, f'Password was reset for {database.database_user}. Save the new password now.')
    else:
        messages.warning(request, f'Password reset task ended with status: {task.get_status_display()}')

    tasks = owned_queryset(ServerTask.objects.filter(command__icontains=f'database={database.database_name}'), request.user)[:10]
    return render(request, 'databases/detail.html', {
        'active_nav': 'databases',
        'database': database,
        'tasks': tasks,
        'generated_password': new_password,
        'just_created': False,
        'password_reset_form': DatabasePasswordResetForm(),
        'can_manage_credentials': True,
    })


@login_required
def connection_test(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.all(), request.user, pk=pk)
    if not _admin_required(request):
        return redirect(database.get_absolute_url())
    if request.method != 'POST':
        return redirect(database.get_absolute_url())
    try:
        task = test_database_connection(database, created_by=request.user)
    except Exception as exc:
        messages.error(request, f'Database connection test failed: {exc}')
    else:
        if task.status == ServerTask.Status.SUCCESS:
            messages.success(request, f'Database connection test succeeded for {database.database_name}.')
        else:
            messages.warning(request, f'Connection test ended with status: {task.get_status_display()}')
    return redirect(database.get_absolute_url())


@login_required
def download_credentials(request, pk):
    database = database_object_or_404(DatabaseAccount.objects.select_related('website'), request.user, pk=pk)
    if not _admin_required(request):
        return redirect(database.get_absolute_url())
    content = _credential_text(database)
    response = HttpResponse(content, content_type='text/plain; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="{database.database_name}-credentials.txt"'
    create_task(
        title=f'Download credentials for {database.database_name}',
        task_type=ServerTask.TaskType.OTHER,
        command=f'credentials:download database={database.database_name} user={database.database_user}',
        created_by=request.user,
        status=ServerTask.Status.SUCCESS,
    ).mark_success(output='Database credentials were downloaded by an authorized panel admin.')
    return response



def _phase51_filter_queryset(request, queryset):
    """Phase 51 helper: filter queryset for current user without changing admin access."""
    return resource_queryset_for_user(request.user, queryset)


def _phase51_get_object(request, queryset, **lookup):
    """Phase 51 helper: fetch an object through object-level access rules."""
    return get_resource_or_403(request.user, queryset, **lookup)


def _phase51_require_destructive(request, obj=None):
    """Phase 51 helper: protect destructive actions."""
    return ensure_destructive_access(request.user, obj)

