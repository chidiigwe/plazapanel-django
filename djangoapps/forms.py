import re
from django import forms

MODULE = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+$')


def parse_environment(text):
    result = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, sep, value = line.partition('=')
        if not sep or not re.fullmatch(r'[A-Z][A-Z0-9_]*', key):
            raise forms.ValidationError('Use one KEY=value per line, with uppercase variable names.')
        if key.startswith(('LD_', 'PYTHON', 'GUNICORN')) or key in {'PATH', 'HOME', 'DJANGO_SETTINGS_MODULE', 'PLAZAPANEL_ORIGINAL_SETTINGS'}:
            raise forms.ValidationError(f'{key} is reserved by the deployment service.')
        if '\x00' in value or '\r' in value:
            raise forms.ValidationError('Environment values must be single lines without null bytes.')
        result[key] = value
    return result


class DeployForm(forms.Form):
    package = forms.FileField(required=False, help_text='ZIP containing manage.py and requirements.txt, optionally inside one project folder. Exclude .env, virtual environments and production databases. Or leave this empty to deploy the project files staged in this site\'s file manager (Staging root) instead.')
    settings_module = forms.CharField(initial='config.settings', help_text='For example config.settings or core.settings.production')
    wsgi_module = forms.CharField(initial='config.wsgi:application')
    python_version = forms.ChoiceField(choices=[('3.12', 'Python 3.12'), ('3.11', 'Python 3.11'), ('3.13', 'Python 3.13')])
    environment = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 7, 'autocomplete': 'off'}), help_text='KEY=value, without shell quoting. Include database settings and your SECRET_KEY. Values are stored privately and never redisplayed. Blank keeps existing values; submitted keys update existing values.')
    run_migrations = forms.BooleanField(required=False, initial=True, help_text='Run migrate. Database changes are not reversed by code rollback.')

    def clean_package(self):
        package = self.cleaned_data['package']
        if package is None:
            return None
        if not package.name.lower().endswith('.zip') or package.size > 512 * 1024 * 1024:
            raise forms.ValidationError('Upload a ZIP no larger than 512 MiB.')
        return package

    def clean_settings_module(self):
        value = self.cleaned_data['settings_module']
        if not MODULE.fullmatch(value):
            raise forms.ValidationError('Enter a dotted Python settings module.')
        return value

    def clean_wsgi_module(self):
        value = self.cleaned_data['wsgi_module']
        if not value.endswith(':application') or not MODULE.fullmatch(value.split(':')[0]):
            raise forms.ValidationError('Use a dotted WSGI module followed by :application.')
        return value

    def clean_environment(self):
        return parse_environment(self.cleaned_data['environment'])
