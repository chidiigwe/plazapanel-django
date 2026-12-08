from django.contrib import admin

from .models import Website


@admin.register(Website)
class WebsiteAdmin(admin.ModelAdmin):
    list_display = (
        'domain',
        'client_site_category',
        'runtime',
        'app_template',
        'php_version',
        'service_level',
        'is_active',
        'is_suspended',
        'is_provisioned',
        'created_at',
    )
    list_filter = (
        'client_site_category',
        'runtime',
        'app_template',
        'php_version',
        'service_level',
        'site_type',
        'managed_by_team',
        'client_can_manage_files',
        'client_can_deploy',
        'is_active',
        'is_suspended',
        'is_provisioned',
        'ssl_enabled',
        'php_enabled',
        'php_version',
        'created_at',
    )
    search_fields = ('domain', 'document_root', 'system_user', 'notes')
    readonly_fields = ('created_at', 'updated_at', 'provisioned_at')
    fieldsets = (
        ('Client-facing managed service', {
            'fields': ('domain', 'client_site_category', 'service_level', 'managed_by_team', 'client_can_manage_files', 'client_can_deploy')
        }),
        ('Admin technical configuration', {
            'fields': ('runtime', 'app_template', 'site_type', 'php_version', 'system_user', 'document_root', 'notes')
        }),
        ('Provisioning status', {
            'fields': ('is_active', 'is_suspended', 'is_provisioned', 'provisioned_at', 'nginx_config_path', 'nginx_enabled_path')
        }),
        ('Runtime flags', {'fields': ('php_enabled', 'ssl_enabled', 'force_https')}),
        ('Audit', {'fields': ('created_by', 'created_at', 'updated_at')}),
    )

# Phase 37.2: Django/Python hosting fields admin helper.
try:
    from .models import Website
    from django.contrib import admin

    django_fieldset = (
        "Django/Python Hosting",
        {
            "fields": (
                "django_project_name",
                "django_project_module",
                "django_settings_module",
                "django_wsgi_module",
                "python_version",
                "app_root",
                "source_path",
                "venv_path",
                "requirements_path",
                "env_file_path",
                "static_root",
                "media_root",
                "gunicorn_service_name",
                "gunicorn_socket_path",
                "postgresql_database_name",
                "postgresql_database_user",
                "postgresql_database_host",
            ),
            "classes": ("collapse",),
        },
    )

    website_admin = admin.site._registry.get(Website)
    if website_admin and hasattr(website_admin, "fieldsets") and website_admin.fieldsets:
        if not any(fs[0] == "Django/Python Hosting" for fs in website_admin.fieldsets):
            website_admin.fieldsets = tuple(website_admin.fieldsets) + (django_fieldset,)
except Exception:
    pass
