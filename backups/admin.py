from django.contrib import admin

from .models import BackupJob


@admin.register(BackupJob)
class BackupJobAdmin(admin.ModelAdmin):
    list_display = ('id', 'backup_type', 'target_label', 'status', 'human_file_size', 'created_by', 'created_at')
    list_filter = ('backup_type', 'status', 'created_at')
    search_fields = ('website__domain', 'database__database_name', 'file_path', 'checksum', 'notes')
    readonly_fields = ('created_at', 'updated_at', 'created_by', 'started_at', 'completed_at')
    autocomplete_fields = ('website', 'database')
