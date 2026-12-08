from django import forms

from core.permissions import owned_queryset
from websites.models import Website

from .models import DatabaseAccount, normalize_mysql_identifier


class DatabaseAccountForm(forms.ModelForm):
    generate_password = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
        help_text='Generate a strong password automatically. Recommended.',
    )
    raw_password = forms.CharField(
        required=False,
        label='Custom password',
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'Leave blank to generate automatically', 'autocomplete': 'new-password'}),
    )

    class Meta:
        model = DatabaseAccount
        fields = ['website', 'database_name', 'database_user', 'database_host', 'is_active', 'notes']
        widgets = {
            'website': forms.Select(attrs={'class': 'form-input'}),
            'database_name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'pp_example_db'}),
            'database_user': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'pp_example_user'}),
            'database_host': forms.TextInput(attrs={'class': 'form-input'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
            'notes': forms.Textarea(attrs={'class': 'form-input min-h-28', 'rows': 4, 'placeholder': 'Internal note for this database record.'}),
        }
        help_texts = {
            'database_name': 'Leave blank to auto-generate a safe MariaDB database name.',
            'database_user': 'Leave blank to auto-generate a safe MariaDB username.',
            'database_host': 'Use localhost for the first single-server MVP.',
        }

    def __init__(self, *args, **kwargs):
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        self.fields['website'].queryset = owned_queryset(Website.objects.order_by('domain'), self.user) if self.user else Website.objects.order_by('domain')
        self.fields['website'].required = False
        self.fields['website'].empty_label = 'No website assigned yet'
        self.fields['database_name'].required = False
        self.fields['database_user'].required = False

    def clean_database_name(self):
        value = normalize_mysql_identifier(self.cleaned_data.get('database_name'))
        if not value:
            return value
        qs = DatabaseAccount.objects.filter(database_name=value)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A database with this name already exists.')
        return value

    def clean_database_user(self):
        value = normalize_mysql_identifier(self.cleaned_data.get('database_user'))
        if not value:
            return value
        qs = DatabaseAccount.objects.filter(database_user=value)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A database user with this name already exists.')
        return value

    def clean(self):
        cleaned = super().clean()
        website = cleaned.get('website')
        if not self.instance.pk and (not cleaned.get('database_name') or not cleaned.get('database_user')):
            generated = DatabaseAccount.generate_credentials(website)
            if not cleaned.get('database_name'):
                cleaned['database_name'] = generated.database_name
                self.instance.database_name = generated.database_name
            if not cleaned.get('database_user'):
                cleaned['database_user'] = generated.database_user
                self.instance.database_user = generated.database_user
        if not cleaned.get('generate_password') and not cleaned.get('raw_password') and not self.instance.pk:
            self.add_error('raw_password', 'Enter a custom password or keep automatic password generation enabled.')
        return cleaned


class DatabasePasswordResetForm(forms.Form):
    generate_password = forms.BooleanField(
        required=False,
        initial=True,
        label='Generate strong password automatically',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
    )
    raw_password = forms.CharField(
        required=False,
        label='Custom new password',
        widget=forms.PasswordInput(attrs={'class': 'form-input', 'placeholder': 'Leave blank if generating automatically', 'autocomplete': 'new-password'}),
        help_text='Use only when you need to set a specific password. Otherwise, generate one automatically.',
    )
    confirm = forms.BooleanField(
        required=True,
        label='I understand this will replace the saved database password and update MariaDB if provisioned.',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
    )

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('generate_password') and not cleaned.get('raw_password'):
            self.add_error('raw_password', 'Enter a custom password or keep automatic password generation enabled.')
        return cleaned
