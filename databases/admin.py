from django.contrib import admin

from .models import DatabaseAccount


@admin.register(DatabaseAccount)
class DatabaseAccountAdmin(admin.ModelAdmin):
    list_display = ('database_name', 'database_user', 'website', 'database_host', 'is_active', 'is_provisioned', 'provisioned_at', 'created_at')
    list_filter = ('is_active', 'is_provisioned', 'database_host', 'created_at')
    search_fields = ('database_name', 'database_user', 'website__domain', 'notes')
    readonly_fields = ('created_at', 'updated_at', 'created_by', 'password_secret', 'provisioned_at')
    autocomplete_fields = ('website',)
