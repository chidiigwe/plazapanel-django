import re
import random
from dataclasses import dataclass

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from django.utils.text import slugify

from websites.models import Website

MYSQL_IDENTIFIER_RE = re.compile(r'^[A-Za-z0-9_]{2,64}$')


def normalize_mysql_identifier(value: str) -> str:
    value = (value or '').strip().lower().replace('-', '_').replace('.', '_')
    value = re.sub(r'[^a-z0-9_]', '', value)
    value = re.sub(r'_+', '_', value).strip('_')
    return value[:64]


def validate_mysql_identifier(value):
    if not MYSQL_IDENTIFIER_RE.match(value or ''):
        raise ValidationError('Use 2–64 letters, numbers, or underscores only.')


def generate_secure_password(length: int = 24) -> str:
    """Generate a MariaDB-friendly password without shell-sensitive punctuation."""
    alphabet = 'abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789_-@%+=' 
    return ''.join(random.choice(alphabet) for _ in range(length))


def _base_from_website(website):
    if website:
        base = slugify(website.domain.replace('.', '-')).replace('-', '_')
    else:
        base = 'site'
    return normalize_mysql_identifier(base)[:32] or 'site'


@dataclass(frozen=True)
class GeneratedDatabaseCredentials:
    database_name: str
    database_user: str
    password: str


class DatabaseAccount(models.Model):
    website = models.ForeignKey(
        Website,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='database_accounts',
        help_text='Optional website this database belongs to.',
    )
    database_name = models.CharField(max_length=64, unique=True, validators=[validate_mysql_identifier])
    database_user = models.CharField(max_length=64, unique=True, validators=[validate_mysql_identifier])
    password_secret = models.TextField(blank=True, help_text='Signed credential token. Real encrypted storage will be added before production release.')
    database_host = models.CharField(max_length=128, default='localhost')
    is_active = models.BooleanField(default=True)
    is_provisioned = models.BooleanField(default=False, help_text='True after real MariaDB provisioning completed successfully.')
    provisioned_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='database_accounts_created',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['database_name']
        indexes = [
            models.Index(fields=['database_name']),
            models.Index(fields=['database_user']),
            models.Index(fields=['is_active', 'is_provisioned']),
        ]

    def __str__(self):
        return self.database_name

    def clean(self):
        self.database_name = normalize_mysql_identifier(self.database_name)
        self.database_user = normalize_mysql_identifier(self.database_user)
        validate_mysql_identifier(self.database_name)
        validate_mysql_identifier(self.database_user)

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('databases:detail', kwargs={'pk': self.pk})

    def set_password(self, raw_password: str):
        if not raw_password:
            raw_password = generate_secure_password()
        self.password_secret = signing.dumps({'password': raw_password}, salt='plazapanel.database.password')
        return raw_password

    def get_password(self) -> str:
        if not self.password_secret:
            return ''
        try:
            payload = signing.loads(self.password_secret, salt='plazapanel.database.password')
            return payload.get('password', '')
        except signing.BadSignature:
            return ''

    @classmethod
    def generate_credentials(cls, website=None):
        base = _base_from_website(website)
        prefix = normalize_mysql_identifier(getattr(settings, 'PLAZAPANEL_DB_PREFIX', 'pp'))[:10] or 'pp'
        suffix = ''.join(random.choice('abcdef0123456789') for _ in range(6))
        database_name = normalize_mysql_identifier(f'{prefix}_{base}_{suffix}')[:64]
        database_user = normalize_mysql_identifier(f'{prefix}u_{base[:24]}_{suffix}')[:64]
        password = generate_secure_password()
        return GeneratedDatabaseCredentials(database_name=database_name, database_user=database_user, password=password)

    @property
    def status_label(self):
        if not self.is_active:
            return 'Disabled'
        if self.is_provisioned:
            return 'Provisioned in MariaDB'
        return 'Record only'

    @property
    def status_class(self):
        if not self.is_active:
            return 'status-cancelled'
        if self.is_provisioned:
            return 'status-success'
        return 'status-pending'
