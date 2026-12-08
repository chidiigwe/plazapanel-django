from django.contrib import admin
from .models import SSLCertificate

@admin.register(SSLCertificate)
class SSLCertificateAdmin(admin.ModelAdmin):
    list_display = ('domain', 'website', 'status', 'issuer', 'auto_renew', 'force_https', 'expires_at', 'created_at')
    list_filter = ('status', 'auto_renew', 'force_https', 'issuer', 'created_at')
    search_fields = ('domain', 'website__domain', 'issuer', 'certificate_path', 'notes')
    readonly_fields = ('created_at', 'updated_at', 'last_checked_at', 'last_error')
    autocomplete_fields = ('website',)
