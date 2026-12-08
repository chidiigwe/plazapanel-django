from django.contrib import admin

from .models import SupportRequest, WebsiteAccess


@admin.register(WebsiteAccess)
class WebsiteAccessAdmin(admin.ModelAdmin):
    list_display = ("user", "website", "role", "is_active", "can_create_support_requests", "can_view_technical_summary", "granted_at")
    list_filter = ("role", "is_active", "can_create_support_requests", "can_view_technical_summary", "granted_at")
    search_fields = ("user__username", "user__email", "website__domain", "notes")
    autocomplete_fields = ("user", "website", "granted_by")
    readonly_fields = ("granted_at",)


@admin.register(SupportRequest)
class SupportRequestAdmin(admin.ModelAdmin):
    list_display = ("subject", "website", "request_type", "priority", "status", "created_by", "created_at")
    list_filter = ("status", "priority", "request_type", "client_can_view", "created_at")
    search_fields = ("subject", "message", "admin_response", "website__domain", "created_by__username", "created_by__email")
    readonly_fields = ("created_at", "updated_at", "resolved_at")
    autocomplete_fields = ("website", "created_by")
