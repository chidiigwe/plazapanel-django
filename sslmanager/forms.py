from django import forms
from core.permissions import owned_queryset
from websites.models import Website
from .models import SSLCertificate


class SSLCertificateForm(forms.ModelForm):
    class Meta:
        model = SSLCertificate
        fields = ['website', 'domain', 'issuer', 'status', 'issued_at', 'expires_at', 'auto_renew', 'force_https', 'certificate_path', 'private_key_path', 'notes']
        widgets = {
            'website': forms.Select(attrs={'class': 'form-input'}),
            'domain': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'example.com'}),
            'issuer': forms.TextInput(attrs={'class': 'form-input'}),
            'status': forms.Select(attrs={'class': 'form-input'}),
            'issued_at': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}),
            'expires_at': forms.DateTimeInput(attrs={'class': 'form-input', 'type': 'datetime-local'}),
            'certificate_path': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '/etc/letsencrypt/live/example.com/fullchain.pem'}),
            'private_key_path': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '/etc/letsencrypt/live/example.com/privkey.pem'}),
            'notes': forms.Textarea(attrs={'class': 'form-input', 'rows': 4}),
            'auto_renew': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-white/10 bg-slate-900 text-plaza-400'}),
            'force_https': forms.CheckboxInput(attrs={'class': 'h-4 w-4 rounded border-white/10 bg-slate-900 text-plaza-400'}),
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        used = SSLCertificate.objects.values_list('website_id', flat=True)
        qs = owned_queryset(Website.objects.order_by('domain'), self.user) if self.user else Website.objects.order_by('domain')
        if self.instance and self.instance.pk:
            base_qs = owned_queryset(Website.objects.all(), self.user) if self.user else Website.objects.all()
            qs = base_qs.filter(pk=self.instance.website_id) | base_qs.exclude(pk__in=used)
        else:
            qs = qs.exclude(pk__in=used)
        self.fields['website'].queryset = qs.distinct()

    def clean(self):
        cleaned = super().clean()
        website = cleaned.get('website')
        domain = cleaned.get('domain')
        if website and not domain:
            cleaned['domain'] = website.domain
        if website and domain:
            normalized = domain.strip().lower().replace('http://', '').replace('https://', '').split('/')[0].split(':')[0].strip('.')
            if normalized.startswith('www.'):
                normalized = normalized[4:]
            if normalized != website.domain:
                raise forms.ValidationError('For Phase 10, the SSL certificate domain must match the assigned website domain.')
        return cleaned
