import re
from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils.text import slugify


DOMAIN_RE = re.compile(
    r'^(?=.{1,253}$)(?!-)([A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63}$'
)


def normalize_domain(value: str) -> str:
    """Normalize a domain for PlazaPanel records without doing DNS/server work."""
    value = (value or '').strip().lower()
    value = value.replace('http://', '').replace('https://', '')
    value = value.split('/')[0].split(':')[0].strip('.')
    if value.startswith('www.'):
        value = value[4:]
    return value


def validate_domain(value):
    domain = normalize_domain(value)
    if not DOMAIN_RE.match(domain):
        raise ValidationError('Enter a valid domain name, for example example.com.')


class Website(models.Model):
    class SiteType(models.TextChoices):
        STATIC = 'static', 'Static HTML'
        PHP = 'php', 'PHP site'

    class ClientSiteCategory(models.TextChoices):
        BUSINESS = 'business', 'Business Website'
        LANDING = 'landing', 'Landing Page'
        WORDPRESS = 'wordpress', 'WordPress Website'
        ONLINE_STORE = 'online_store', 'Online Store'
        CUSTOM_APP = 'custom_app', 'Custom Web Application'
        MIGRATION = 'migration', 'Managed Migration'

    class Runtime(models.TextChoices):
        STATIC = 'static', 'Static HTML'
        PHP = 'php', 'PHP'
        PYTHON = 'python', 'Python App'
        NODE = 'node', 'Node.js App'
        MANAGED = 'managed', 'Managed by Website Plaza'

    class AppTemplate(models.TextChoices):
        PLAIN_STATIC = 'plain_static', 'Plain HTML/CSS/JS'
        PLAIN_PHP = 'plain_php', 'Plain PHP'
        WORDPRESS = 'wordpress', 'WordPress'
        JOOMLA = 'joomla', 'Joomla'
        DRUPAL = 'drupal', 'Drupal'
        LARAVEL = 'laravel', 'Laravel'
        CODEIGNITER = 'codeigniter', 'CodeIgniter'
        DJANGO = 'django', 'Django'
        FLASK = 'flask', 'Flask'
        FASTAPI = 'fastapi', 'FastAPI'
        EXPRESS = 'express', 'Express / Node.js'
        CUSTOM = 'custom', 'Custom / Other'

    class ServiceLevel(models.TextChoices):
        MANAGED_BASIC = 'managed_basic', 'Managed Basic'
        MANAGED_STANDARD = 'managed_standard', 'Managed Standard'
        MANAGED_PREMIUM = 'managed_premium', 'Managed Premium'
        INTERNAL = 'internal', 'Internal / Admin Only'

    domain = models.CharField(max_length=253, unique=True, validators=[validate_domain])
    site_type = models.CharField(max_length=20, choices=SiteType.choices, default=SiteType.STATIC, help_text='Current provisioning mode. Python/Node runtimes are recorded separately until runtime support is implemented.')
    client_site_category = models.CharField(max_length=30, choices=ClientSiteCategory.choices, default=ClientSiteCategory.BUSINESS)
    runtime = models.CharField(max_length=20, choices=Runtime.choices, default=Runtime.STATIC)
    app_template = models.CharField(max_length=30, choices=AppTemplate.choices, default=AppTemplate.PLAIN_STATIC)
    service_level = models.CharField(max_length=30, choices=ServiceLevel.choices, default=ServiceLevel.MANAGED_STANDARD)
    managed_by_team = models.BooleanField(default=True, help_text='True when Website Plaza/PlazaPanel admins manage the technical setup for the client.')
    client_can_manage_files = models.BooleanField(default=False, help_text='Allow non-staff client users to access the file manager for this website.')
    client_can_deploy = models.BooleanField(default=False, help_text='Allow non-staff client users to upload/deploy ZIP packages for this website.')
    system_user = models.CharField(max_length=64, blank=True)
    document_root = models.CharField(max_length=255, blank=True)
    php_enabled = models.BooleanField(default=False)
    php_version = models.CharField(max_length=10, blank=True, default='8.3', help_text='Admin-facing PHP-FPM version used for PHP sites, WordPress, Laravel, CodeIgniter, and other PHP apps.')
    ssl_enabled = models.BooleanField(default=False)
    force_https = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_suspended = models.BooleanField(default=False)
    is_provisioned = models.BooleanField(default=False, help_text='True after PlazaPanel has created the site files/config on the server.')
    provisioned_at = models.DateTimeField(null=True, blank=True)
    nginx_config_path = models.CharField(max_length=255, blank=True)
    nginx_enabled_path = models.CharField(max_length=255, blank=True)

    # Phase 37.2 — Django/Python managed app metadata.
    django_project_name = models.CharField(max_length=120, blank=True, help_text="Human-readable Django project name.")
    django_project_module = models.CharField(max_length=120, blank=True, help_text="Python module containing settings.py, for example core or config.")
    django_settings_module = models.CharField(max_length=180, blank=True, help_text="Django settings module, for example core.settings.")
    django_wsgi_module = models.CharField(max_length=180, blank=True, help_text="WSGI application path, for example core.wsgi:application.")
    python_version = models.CharField(max_length=40, blank=True, default="3.12", help_text="Python version used by the application.")
    app_root = models.CharField(max_length=500, blank=True, help_text="Application root directory.")
    source_path = models.CharField(max_length=500, blank=True, help_text="Django source code path.")
    venv_path = models.CharField(max_length=500, blank=True, help_text="Python virtual environment path.")
    requirements_path = models.CharField(max_length=500, blank=True, help_text="requirements.txt path.")
    env_file_path = models.CharField(max_length=500, blank=True, help_text=".env file path.")
    static_root = models.CharField(max_length=500, blank=True, help_text="Django STATIC_ROOT path.")
    media_root = models.CharField(max_length=500, blank=True, help_text="Django MEDIA_ROOT path.")
    gunicorn_service_name = models.CharField(max_length=160, blank=True, help_text="systemd service name for Gunicorn.")
    gunicorn_socket_path = models.CharField(max_length=500, blank=True, help_text="Gunicorn Unix socket path, if used.")
    postgresql_database_name = models.CharField(max_length=120, blank=True)
    postgresql_database_user = models.CharField(max_length=120, blank=True)
    postgresql_database_host = models.CharField(max_length=160, blank=True, default="localhost")
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='websites_created',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)


    @property
    def is_django_app(self):
        return self.runtime == "python" or self.site_type == "python" or bool(self.django_project_module or self.django_wsgi_module)

    @property
    def django_runtime_summary(self):
        if not self.is_django_app:
            return "Not a Django/Python app"
        module = self.django_project_module or "module not set"
        py = self.python_version or "Python"
        return f"{py} · {module}"

    @property
    def django_service_summary(self):
        if self.gunicorn_service_name:
            return self.gunicorn_service_name
        if self.domain:
            return f"{self.domain}.service"
        return "Gunicorn service not set"
    class Meta:
        ordering = ['domain']
        indexes = [
            models.Index(fields=['domain']),
            models.Index(fields=['is_active', 'is_suspended']),
            models.Index(fields=['is_provisioned'], name='websites_we_is_prov_4d0c2a_idx'),
            models.Index(fields=['site_type']),
            models.Index(fields=['client_site_category'], name='websites_we_client_9b21_idx'),
            models.Index(fields=['runtime'], name='websites_we_runtime_8a12_idx'),
            models.Index(fields=['app_template'], name='websites_we_app_tpl_1f45_idx'),
            models.Index(fields=['php_version'], name='websites_we_php_ver_2d33_idx'),
        ]

    def __str__(self):
        return self.domain

    def clean(self):
        self.domain = normalize_domain(self.domain)
        validate_domain(self.domain)
        if self.site_type == self.SiteType.PHP or self.runtime == self.Runtime.PHP or self.app_template in {self.AppTemplate.PLAIN_PHP, self.AppTemplate.WORDPRESS, self.AppTemplate.JOOMLA, self.AppTemplate.DRUPAL, self.AppTemplate.LARAVEL, self.AppTemplate.CODEIGNITER}:
            self.site_type = self.SiteType.PHP
            self.php_enabled = True
            if not self.php_version:
                self.php_version = '8.3'
        elif self.runtime == self.Runtime.STATIC:
            self.site_type = self.SiteType.STATIC
            self.php_enabled = False
        elif self.runtime in {self.Runtime.PYTHON, self.Runtime.NODE}:
            # Python/Node runtime support is recorded now and provisioned in later phases.
            # Keep current Nginx provisioning mode static until a proper app runner exists.
            self.site_type = self.SiteType.STATIC
            self.php_enabled = False
        if not self.system_user:
            base = slugify(self.domain.replace('.', '-')).replace('-', '')[:20]
            self.system_user = f'wp_{base}'[:32] or 'wp_site'
        if not self.document_root:
            self.document_root = self.default_document_root()
        if self.document_root:
            path = PurePosixPath(self.document_root)
            path_text = str(path)
            allowed_root = getattr(settings, 'PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel').rstrip('/') + '/'

            runtime_blob = f"{self.runtime} {self.app_template} {self.django_project_name} {self.django_project_module} {self.django_wsgi_module}".lower()
            is_python_django = any(
                keyword in runtime_blob
                for keyword in ["python", "django", "flask", "fastapi", "wsgi", "asgi"]
            )

            if is_python_django:
                allowed_roots = (
                    "/home/",
                    "/srv/",
                    "/opt/",
                    allowed_root,
                )
                if not path_text.startswith(allowed_roots):
                    raise ValidationError({
                        'document_root': 'For Django/Python sites, document root must stay under /home/, /srv/, /opt/, or the configured PlazaPanel web root.'
                    })
            else:
                if not path_text.startswith(allowed_root):
                    raise ValidationError({'document_root': f'Document root must stay under {allowed_root}.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def default_document_root(self):
        return f"{getattr(settings, 'PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel').rstrip('/')}/{self.domain}/public_html"

    def get_absolute_url(self):
        return reverse('websites:detail', kwargs={'pk': self.pk})

    @property
    def status_label(self):
        if self.is_suspended:
            return 'Suspended'
        if not self.is_active:
            return 'Disabled'
        return 'Active'

    @property
    def status_class(self):
        if self.is_suspended:
            return 'status-failed'
        if not self.is_active:
            return 'status-cancelled'
        return 'status-success'


    @property
    def client_label(self):
        return self.get_client_site_category_display()

    @property
    def technical_label(self):
        return f"{self.get_runtime_display()} · {self.get_app_template_display()}"

    @property
    def is_advanced_runtime(self):
        return self.runtime in {self.Runtime.PYTHON, self.Runtime.NODE}


    @property
    def php_runtime_label(self):
        if not self.php_enabled:
            return 'Not a PHP site'
        return f"PHP {self.php_version or 'default'}"

    @property
    def php_fpm_socket(self):
        version = self.php_version or '8.3'
        return f"/run/php/php{version}-fpm.sock"

    @property
    def php_fpm_service(self):
        version = self.php_version or '8.3'
        return f"php{version}-fpm"

    @property
    def client_controls_summary(self):
        if self.managed_by_team and not self.client_can_manage_files and not self.client_can_deploy:
            return 'Managed by Website Plaza team'
        controls = []
        if self.client_can_manage_files:
            controls.append('File manager')
        if self.client_can_deploy:
            controls.append('ZIP deployment')
        return ', '.join(controls) if controls else 'View-only client access'


class UploadSession(models.Model):
    """A manifest-first file-manager upload.

    The client declares the whole tree it intends to send (folders —
    including empty ones — and files with their sizes) before any file
    travels. The session is the durable, server-side record of that
    intent: folders are created up front, files are confirmed one by
    one against it, and re-opening the same manifest resumes where a
    previous attempt stopped instead of starting over.
    """

    class State(models.TextChoices):
        OPEN = 'open', 'Open'
        UPLOADING = 'uploading', 'Uploading'
        COMPLETE = 'complete', 'Complete'
        INCOMPLETE = 'incomplete', 'Incomplete'
        ABANDONED = 'abandoned', 'Abandoned'

    # A session in one of these states is re-opened when the same
    # manifest is submitted again (the resume path).
    REUSABLE_STATES = (State.OPEN, State.UPLOADING, State.INCOMPLETE)

    website = models.ForeignKey(
        Website, on_delete=models.CASCADE, related_name='upload_sessions'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='upload_sessions',
    )
    root_key = models.CharField(max_length=32)
    base_path = models.CharField(max_length=1024, blank=True, default='')
    fingerprint = models.CharField(max_length=64, db_index=True)
    state = models.CharField(
        max_length=16, choices=State.choices, default=State.OPEN, db_index=True
    )
    verify_report = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        indexes = [
            models.Index(fields=['website', 'fingerprint']),
        ]

    def __str__(self):
        return f'Upload session {self.pk} for {self.website} ({self.state})'


class UploadEntry(models.Model):
    """One folder or file declared in an UploadSession's manifest."""

    class State(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PRESENT = 'present', 'Already on the server'
        CONFIRMED = 'confirmed', 'Confirmed'
        FAILED = 'failed', 'Failed'
        REFUSED = 'refused', 'Refused'

    session = models.ForeignKey(
        UploadSession, on_delete=models.CASCADE, related_name='entries'
    )
    rel_path = models.CharField(max_length=1024)
    is_dir = models.BooleanField(default=False)
    size = models.BigIntegerField(default=0)
    state = models.CharField(
        max_length=16, choices=State.choices, default=State.PENDING, db_index=True
    )
    error = models.TextField(blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['rel_path']
        constraints = [
            models.UniqueConstraint(
                fields=['session', 'rel_path'], name='uniq_upload_entry_path'
            ),
        ]
        indexes = [
            models.Index(fields=['session', 'state']),
        ]

    def __str__(self):
        kind = 'dir' if self.is_dir else 'file'
        return f'{kind} {self.rel_path} ({self.state})'
