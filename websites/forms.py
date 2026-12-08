from django import forms

from .models import Website, normalize_domain
from server.php_versions import get_php_version_choices
from websites.php_versions import php_version_choices
from websites.php_form_workflow import get_php_form_choices


class WebsiteForm(forms.ModelForm):
    class Meta:
        model = Website
        fields = [
            'domain',
            'client_site_category',
            'runtime',
            'app_template',
            'service_level',
            'managed_by_team',
            'client_can_manage_files',
            'client_can_deploy',
            'site_type',
            'php_version',
            'system_user',
            'document_root',
            'is_active',
            'notes',
        
            'django_project_name',
            'django_project_module',
            'django_wsgi_module',
            'django_settings_module',
            'python_version',
            'source_path',
            'app_root',
            'venv_path',
            'requirements_path',
            'env_file_path',
            'static_root',
            'media_root',
            'gunicorn_service_name',
            'gunicorn_socket_path',
            'postgresql_database_name',
            'postgresql_database_user',
            'postgresql_database_host',]
        widgets = {
            'domain': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'example.com'}),
            'client_site_category': forms.Select(attrs={'class': 'form-input'}),
            'runtime': forms.Select(attrs={'class': 'form-input'}),
            'app_template': forms.Select(attrs={'class': 'form-input'}),
            'service_level': forms.Select(attrs={'class': 'form-input'}),
            'managed_by_team': forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
            'client_can_manage_files': forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
            'client_can_deploy': forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
            'site_type': forms.Select(attrs={'class': 'form-input'}),
            'php_version': forms.Select(attrs={'class': 'form-input'}),
            'system_user': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'testdjango'}),
            'document_root': forms.TextInput(attrs={'class': 'form-input', 'placeholder': '/var/www/plazapanel/example.com/public_html'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
            'notes': forms.Textarea(attrs={'class': 'form-input min-h-28', 'rows': 4, 'placeholder': 'Internal note for this website record.'}),
        }
        help_texts = {
            'client_site_category': 'Client-friendly category. This is what non-programmer clients understand.',
            'runtime': 'Admin-facing runtime. Python/Node are recorded now; app-runner provisioning comes in later phases.',
            'app_template': 'Admin-facing recipe/framework. Used for future WordPress, Laravel, Django, Flask, Node, etc.',
            'service_level': 'Managed hosting level sold through Website Plaza.',
            'site_type': 'Current low-level provisioning mode. PlazaPanel currently provisions Static/PHP Nginx sites.',
            'php_version': 'Admin-facing PHP-FPM version used when this site is a PHP/WordPress/Laravel/CodeIgniter site.',
            'system_user': 'Linux user/account that will own this website. For Django apps, use a clean name such as testdjango.',
            'document_root': 'Leave blank to auto-generate a safe path under /var/www/plazapanel/.',
        }


    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _phase55_php_choices_patch(self)

        # Keep backward compatibility with earlier phases/tests while the UI now renders these fields.
        for field_name in ['client_site_category', 'runtime', 'app_template', 'service_level', 'php_version']:
            if field_name in self.fields:
                self.fields[field_name].required = False

    def clean_domain(self):
        domain = normalize_domain(self.cleaned_data['domain'])
        qs = Website.objects.filter(domain=domain)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A website with this domain already exists.')
        return domain

    def clean(self):
        cleaned = super().clean()
        cleaned['client_site_category'] = cleaned.get('client_site_category') or Website.ClientSiteCategory.BUSINESS
        cleaned['runtime'] = cleaned.get('runtime') or Website.Runtime.STATIC
        cleaned['app_template'] = cleaned.get('app_template') or Website.AppTemplate.PLAIN_STATIC
        cleaned['service_level'] = cleaned.get('service_level') or Website.ServiceLevel.MANAGED_STANDARD
        cleaned['php_version'] = cleaned.get('php_version') or '8.3'
        runtime = cleaned.get('runtime')
        app_template = cleaned.get('app_template')
        if runtime == Website.Runtime.STATIC and app_template not in {Website.AppTemplate.PLAIN_STATIC, Website.AppTemplate.CUSTOM}:
            self.add_error('app_template', 'For a static runtime, use Plain HTML/CSS/JS or Custom.')
        if app_template in {Website.AppTemplate.WORDPRESS, Website.AppTemplate.JOOMLA, Website.AppTemplate.DRUPAL, Website.AppTemplate.LARAVEL, Website.AppTemplate.CODEIGNITER, Website.AppTemplate.PLAIN_PHP} and runtime != Website.Runtime.PHP:
            cleaned['runtime'] = Website.Runtime.PHP
        if app_template in {Website.AppTemplate.DJANGO, Website.AppTemplate.FLASK, Website.AppTemplate.FASTAPI} and runtime != Website.Runtime.PYTHON:
            cleaned['runtime'] = Website.Runtime.PYTHON
        if app_template == Website.AppTemplate.EXPRESS and runtime != Website.Runtime.NODE:
            cleaned['runtime'] = Website.Runtime.NODE
        return cleaned


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    """A FileField whose cleaned value is always a list of files."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            'widget', MultipleFileInput(attrs={'class': 'form-input'})
        )
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single_file_clean = super().clean
        if isinstance(data, (list, tuple)):
            return [single_file_clean(item, initial) for item in data]
        return [single_file_clean(data, initial)]


class WebsiteFileUploadForm(forms.Form):
    uploaded_file = MultipleFileField(
        help_text='Upload one or more files into the current folder. Each file may be up to 512 MB.',
    )

    def clean_uploaded_file(self):
        uploaded = self.cleaned_data['uploaded_file']
        from .fileops import MAX_UPLOAD_BYTES
        files = uploaded if isinstance(uploaded, (list, tuple)) else [uploaded]
        for candidate in files:
            if candidate and candidate.size > MAX_UPLOAD_BYTES:
                raise forms.ValidationError(
                    'That file is larger than the 512 MB per-file limit.'
                )
        return uploaded
    destination_path = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Optional: css/style.css or index.php'}),
        help_text='Leave blank to use the uploaded filename. Use relative paths only.',
    )


class WebsiteFileEditForm(forms.Form):
    path = forms.CharField(widget=forms.HiddenInput())
    content = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-input font-mono min-h-[28rem]', 'rows': 22, 'spellcheck': 'false'}),
    )


class WebsiteFileCreateForm(forms.Form):
    path = forms.CharField(
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'index.html, dbtest.php, css/style.css'}),
        help_text='Use a relative path under public_html. Editable extensions include .html, .css, .js, .txt, .json, .xml, and .php.',
    )
    content = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-input font-mono min-h-[24rem]', 'rows': 18, 'spellcheck': 'false'}),
    )


class WebsiteZipDeployForm(forms.Form):
    package = forms.FileField(
        widget=forms.ClearableFileInput(attrs={'class': 'form-input', 'accept': '.zip,application/zip'}),
        help_text='Upload a .zip package containing the website files to deploy into public_html.',
    )
    replace_existing = forms.BooleanField(
        required=False,
        initial=False,
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
        help_text='Clear existing non-hidden files in public_html before extracting this package.',
    )
    backup_before_deploy = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
        help_text='Create a pre-deployment backup before modifying the site. Recommended.',
    )


class WordPressInstallForm(forms.Form):
    database = forms.ModelChoiceField(
        queryset=None,
        widget=forms.Select(attrs={'class': 'form-input'}),
        help_text='Choose a provisioned database assigned to this website.',
    )
    table_prefix = forms.CharField(
        initial='wp_',
        max_length=30,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'wp_'}),
        help_text='Use a short prefix ending in underscore, for example wp_ or wp1_.',
    )
    backup_before_install = forms.BooleanField(
        required=False,
        initial=True,
        label='Create file backup before installing',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
    )
    replace_existing = forms.BooleanField(
        required=False,
        initial=False,
        label='Replace existing files in public_html',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
        help_text='When selected, PlazaPanel clears public_html before extracting WordPress. Use only after backing up.',
    )
    confirm = forms.BooleanField(
        required=True,
        label='I understand this will install WordPress files into this website.',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
    )

    def __init__(self, *args, website=None, **kwargs):
        super().__init__(*args, **kwargs)
        from databases.models import DatabaseAccount
        qs = DatabaseAccount.objects.filter(website=website, is_active=True).order_by('database_name') if website else DatabaseAccount.objects.none()
        self.fields['database'].queryset = qs

    def clean_table_prefix(self):
        prefix = (self.cleaned_data.get('table_prefix') or 'wp_').strip()
        allowed = set('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_')
        if any(ch not in allowed for ch in prefix):
            raise forms.ValidationError('Use only letters, numbers, and underscores.')
        if not prefix.endswith('_'):
            prefix += '_'
        return prefix


class LaravelInstallForm(forms.Form):
    package = forms.FileField(
        widget=forms.ClearableFileInput(attrs={'class': 'form-input', 'accept': '.zip,application/zip'}),
        help_text='Upload a Laravel or Composer PHP application ZIP. The package should contain composer.json and public/index.php.',
    )
    database = forms.ModelChoiceField(
        queryset=None,
        required=False,
        widget=forms.Select(attrs={'class': 'form-input'}),
        help_text='Optional. Choose a provisioned database assigned to this website.',
    )
    app_name = forms.CharField(
        required=False,
        max_length=120,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Client Website'}),
        help_text='Used in the generated Laravel .env file.',
    )
    app_env = forms.ChoiceField(
        choices=(('production', 'Production'), ('staging', 'Staging'), ('local', 'Local / Development')),
        initial='production',
        widget=forms.Select(attrs={'class': 'form-input'}),
    )
    app_debug = forms.BooleanField(
        required=False,
        initial=False,
        label='Enable APP_DEBUG',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
        help_text='Keep disabled for production websites.',
    )
    backup_before_install = forms.BooleanField(
        required=False,
        initial=True,
        label='Create file backup before installing',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
    )
    replace_existing = forms.BooleanField(
        required=False,
        initial=False,
        label='Replace existing Laravel app directory',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
        help_text='Removes existing files from /var/www/plazapanel/<domain>/app before extraction.',
    )
    run_composer = forms.BooleanField(
        required=False,
        initial=True,
        label='Run composer install',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
        help_text='Requires Composer to be installed on the server.',
    )
    run_migrations = forms.BooleanField(
        required=False,
        initial=False,
        label='Run php artisan migrate --force',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
        help_text='Use only when you are ready to apply database migrations.',
    )
    confirm = forms.BooleanField(
        required=True,
        label='I understand this will install a Laravel/Composer app into this managed website.',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
    )

    def __init__(self, *args, website=None, **kwargs):
        super().__init__(*args, **kwargs)
        from databases.models import DatabaseAccount
        qs = DatabaseAccount.objects.filter(website=website, is_active=True).order_by('database_name') if website else DatabaseAccount.objects.none()
        self.fields['database'].queryset = qs
        self.fields['database'].empty_label = 'No database / configure later'


class ComposerAppInstallForm(forms.Form):
    package = forms.FileField(
        widget=forms.ClearableFileInput(attrs={'class': 'form-input', 'accept': '.zip,application/zip'}),
        help_text='Upload a generic Composer/PHP application ZIP. The package should contain composer.json and a web root with index.php or index.html.',
    )
    database = forms.ModelChoiceField(
        queryset=None,
        required=False,
        widget=forms.Select(attrs={'class': 'form-input'}),
        help_text='Optional. Choose a provisioned database assigned to this website.',
    )
    web_root = forms.CharField(
        initial='public',
        max_length=120,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'public, web, public_html'}),
        help_text='Relative folder Nginx should serve. Common values: public, web, public_html.',
    )
    app_name = forms.CharField(
        required=False,
        max_length=120,
        widget=forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Client Website'}),
        help_text='Used in the generated .env file.',
    )
    app_env = forms.ChoiceField(
        choices=(('production', 'Production'), ('staging', 'Staging'), ('local', 'Local / Development')),
        initial='production',
        widget=forms.Select(attrs={'class': 'form-input'}),
    )
    app_debug = forms.BooleanField(
        required=False,
        initial=False,
        label='Enable APP_DEBUG',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
        help_text='Keep disabled for production websites.',
    )
    writable_paths = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-input min-h-24', 'rows': 3, 'placeholder': 'var\ncache\nstorage'}),
        help_text='Optional. One relative writable directory per line. Leave blank for read-only app files.',
    )
    backup_before_install = forms.BooleanField(
        required=False,
        initial=True,
        label='Create file backup before installing',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
    )
    replace_existing = forms.BooleanField(
        required=False,
        initial=False,
        label='Replace existing app directory',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
        help_text='Removes existing files from /var/www/plazapanel/<domain>/app before extraction.',
    )
    run_composer = forms.BooleanField(
        required=False,
        initial=True,
        label='Run composer install',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-plaza-500 focus:ring-plaza-500'}),
        help_text='Requires Composer to be installed on the server.',
    )
    confirm = forms.BooleanField(
        required=True,
        label='I understand this will install a generic Composer/PHP app into this managed website.',
        widget=forms.CheckboxInput(attrs={'class': 'h-5 w-5 rounded border-white/10 bg-slate-900 text-amber-400 focus:ring-amber-400'}),
    )

    def __init__(self, *args, website=None, **kwargs):
        super().__init__(*args, **kwargs)
        from databases.models import DatabaseAccount
        qs = DatabaseAccount.objects.filter(website=website, is_active=True).order_by('database_name') if website else DatabaseAccount.objects.none()
        self.fields['database'].queryset = qs
        self.fields['database'].empty_label = 'No database / configure later'

    def clean_web_root(self):
        value = (self.cleaned_data.get('web_root') or 'public').strip().strip('/')
        if not value:
            value = 'public'
        parts = value.split('/')
        if any(part in {'', '.', '..'} or part.startswith('.') for part in parts):
            raise forms.ValidationError('Use a safe relative path such as public, web, or public_html.')
        if len(parts) > 3:
            raise forms.ValidationError('Use a simple web root path with at most three levels.')
        return '/'.join(parts)

# Phase 37.2 note:
# Django/Python hosting fields are available on the Website model.
# If WebsiteForm uses an explicit Meta.fields list, add the Django/Python fields where desired.



# Phase 55 PHP version choices patch
def _phase55_php_choices_patch(form):
    if hasattr(form, "fields") and "php_version" in form.fields:
        choices = php_version_choices(include_uninstalled=False)
        form.fields["php_version"].choices = choices
        form.fields["php_version"].widget = forms.Select(
            choices=choices,
            attrs={"class": "form-input"},
        )
        form.fields["php_version"].label = "PHP version"
        form.fields["php_version"].help_text = "Installed PHP-FPM version for PHP/WordPress/Laravel sites."
    return form
