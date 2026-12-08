from django import forms

from core.permissions import database_queryset, owned_queryset
from databases.models import DatabaseAccount
from websites.models import Website

from .models import BackupJob


BASE_INPUT = 'form-input'
CHECKBOX = 'h-4 w-4 rounded border-white/10 bg-slate-900 text-plaza-400 focus:ring-plaza-500'


class BackupJobForm(forms.ModelForm):
    class Meta:
        model = BackupJob
        fields = ['backup_type', 'website', 'database', 'status', 'file_path', 'file_size', 'checksum', 'notes']
        widgets = {
            'backup_type': forms.Select(attrs={'class': BASE_INPUT}),
            'website': forms.Select(attrs={'class': BASE_INPUT}),
            'database': forms.Select(attrs={'class': BASE_INPUT}),
            'status': forms.Select(attrs={'class': BASE_INPUT}),
            'file_path': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': '/var/backups/plazapanel/example.com/full-2026-05-09.tar.gz'}),
            'file_size': forms.NumberInput(attrs={'class': BASE_INPUT, 'min': '0'}),
            'checksum': forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Optional checksum placeholder'}),
            'notes': forms.Textarea(attrs={'class': BASE_INPUT, 'rows': 5, 'placeholder': 'Internal notes about this backup record.'}),
        }
        help_texts = {
            'file_path': 'Optional. When a real backup runs, PlazaPanel records the generated backup path automatically.',
            'file_size': 'Optional. When a real backup runs, PlazaPanel detects and records the file size automatically.',
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        websites = Website.objects.order_by('domain')
        databases = DatabaseAccount.objects.order_by('database_name')
        if self.user:
            websites = owned_queryset(websites, self.user)
            databases = database_queryset(databases, self.user)
        self.fields['website'].queryset = websites
        self.fields['database'].queryset = databases
        self.fields['website'].required = False
        self.fields['database'].required = False
        self.fields['file_path'].required = False
        self.fields['checksum'].required = False
        self.fields['notes'].required = False
        if not self.instance.pk:
            self.fields['status'].initial = BackupJob.Status.PENDING


class BackupRestoreForm(forms.Form):
    confirmation = forms.CharField(
        label='Confirmation',
        help_text='Type RESTORE to confirm this destructive restore action.',
        widget=forms.TextInput(attrs={'class': BASE_INPUT, 'placeholder': 'Type RESTORE'}),
    )
    create_safety_backup = forms.BooleanField(
        required=False,
        initial=True,
        label='Create safety backup before restore',
        help_text='Recommended. PlazaPanel will back up the current website/database before restoring this backup.',
        widget=forms.CheckboxInput(attrs={'class': CHECKBOX}),
    )

    def clean_confirmation(self):
        value = (self.cleaned_data.get('confirmation') or '').strip()
        if value != 'RESTORE':
            raise forms.ValidationError('Type RESTORE exactly to confirm.')
        return value
