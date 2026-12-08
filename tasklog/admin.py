from django.contrib import admin

from .models import ServerTask


@admin.register(ServerTask)
class ServerTaskAdmin(admin.ModelAdmin):
    list_display = ('title', 'task_type', 'status', 'created_by', 'created_at', 'completed_at')
    list_filter = ('status', 'task_type', 'created_at')
    search_fields = ('title', 'command', 'output', 'error', 'created_by__username', 'created_by__email')
    readonly_fields = ('created_at', 'updated_at', 'duration')
    date_hierarchy = 'created_at'
    ordering = ('-created_at',)

    fieldsets = (
        ('Task', {
            'fields': ('title', 'task_type', 'status', 'created_by')
        }),
        ('Execution', {
            'fields': ('command', 'output', 'error')
        }),
        ('Timing', {
            'fields': ('started_at', 'completed_at', 'duration', 'created_at', 'updated_at')
        }),
    )

    def duration(self, obj):
        return obj.duration
