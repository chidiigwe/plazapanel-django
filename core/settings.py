from pathlib import Path
import os
import sys
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name: str, default: str = '') -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


SECRET_KEY = os.getenv('SECRET_KEY', 'dev-only-change-me')
DEBUG = env_bool('DEBUG', True)

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_RELEASE_STAGE, PLAZAPANEL_PHASE


ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', '127.0.0.1,localhost')
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS')

# Use a non-obvious admin route in production, for example:
# PLAZAPANEL_ADMIN_URL=plaza-admin-7d92/
PLAZAPANEL_ADMIN_URL = os.getenv('PLAZAPANEL_ADMIN_URL', 'admin/').strip('/') + '/'

INSTALLED_APPS = [
    'djangoapps',
    'serverfiles',
    'clientportal',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'accounts',
    'dashboard',
    'server',
    'websites',
    'databases',
    'sslmanager',
    'backups',
    'tasklog',
    'releasecheck',
    'brandkit',
    'releaseops',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'brandkit.context_processors.brandkit',
                'core.context_processors.plazapanel_meta',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'America/Regina'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

LOGIN_URL = 'accounts:login'
LOGIN_REDIRECT_URL = 'dashboard:home'
LOGOUT_REDIRECT_URL = 'accounts:login'

SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = os.getenv('SESSION_COOKIE_SAMESITE', 'Lax')
SESSION_EXPIRE_AT_BROWSER_CLOSE = env_bool('SESSION_EXPIRE_AT_BROWSER_CLOSE', False)
SESSION_COOKIE_AGE = int(os.getenv('SESSION_COOKIE_AGE', str(60 * 60 * 8)))
CSRF_COOKIE_HTTPONLY = env_bool('CSRF_COOKIE_HTTPONLY', False)
CSRF_COOKIE_SAMESITE = os.getenv('CSRF_COOKIE_SAMESITE', 'Lax')
X_FRAME_OPTIONS = os.getenv('X_FRAME_OPTIONS', 'DENY')

MESSAGE_STORAGE = 'django.contrib.messages.storage.session.SessionStorage'

# Phase 17 production hardening.
# These defaults are strict when DEBUG=False, while remaining convenient locally.
SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', not DEBUG)
SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', not DEBUG)
CSRF_COOKIE_SECURE = env_bool('CSRF_COOKIE_SECURE', not DEBUG)
SECURE_HSTS_SECONDS = int(os.getenv('SECURE_HSTS_SECONDS', '31536000' if not DEBUG else '0'))
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool('SECURE_HSTS_INCLUDE_SUBDOMAINS', not DEBUG)
SECURE_HSTS_PRELOAD = env_bool('SECURE_HSTS_PRELOAD', False)
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https') if env_bool('SECURE_PROXY_SSL_HEADER', not DEBUG) else None
SECURE_REFERRER_POLICY = os.getenv('SECURE_REFERRER_POLICY', 'same-origin')
SECURE_CONTENT_TYPE_NOSNIFF = env_bool('SECURE_CONTENT_TYPE_NOSNIFF', True)
SECURE_CROSS_ORIGIN_OPENER_POLICY = os.getenv('SECURE_CROSS_ORIGIN_OPENER_POLICY', 'same-origin')

# Keep this disabled by default to avoid breaking Tailwind CDN during local/MVP work.
# Enable later only after moving vendor assets local or configuring CSP explicitly.
PLAZAPANEL_ENABLE_CSP_PLACEHOLDER = env_bool('PLAZAPANEL_ENABLE_CSP_PLACEHOLDER', False)

# PlazaPanel provisioning controls
# Real server provisioning is disabled by default for development safety.
# Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env on a test VPS/container when ready.
PLAZAPANEL_PROVISIONING_ENABLED = env_bool('PLAZAPANEL_PROVISIONING_ENABLED', False)
PLAZAPANEL_WEB_ROOT = os.getenv('PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel')
PLAZAPANEL_USE_NGINX = env_bool('PLAZAPANEL_USE_NGINX', True)
PLAZAPANEL_NGINX_SITES_AVAILABLE = os.getenv('PLAZAPANEL_NGINX_SITES_AVAILABLE', '/etc/nginx/sites-available')
PLAZAPANEL_NGINX_SITES_ENABLED = os.getenv('PLAZAPANEL_NGINX_SITES_ENABLED', '/etc/nginx/sites-enabled')
PLAZAPANEL_NGINX_RELOAD_ENABLED = env_bool('PLAZAPANEL_NGINX_RELOAD_ENABLED', True)
PLAZAPANEL_SERVER_NAME = os.getenv('PLAZAPANEL_SERVER_NAME', '_')

# Phase 29 DNS helper metadata. These are advisory values used by the managed-hosting
# DNS guidance page; they do not change DNS automatically.
PLAZAPANEL_PUBLIC_IP = os.getenv('PLAZAPANEL_PUBLIC_IP', '')
PLAZAPANEL_CONTAINER_IP = os.getenv('PLAZAPANEL_CONTAINER_IP', '')
PLAZAPANEL_DNS_PANEL_DOMAIN = os.getenv('PLAZAPANEL_DNS_PANEL_DOMAIN', '')
PLAZAPANEL_CLOUDFLARE_MODE_NOTE = os.getenv('PLAZAPANEL_CLOUDFLARE_MODE_NOTE', 'Use Cloudflare proxy only when the host reverse proxy and SSL are configured for this domain.')

# Prefix used when PlazaPanel auto-generates database/user names.
PLAZAPANEL_DB_PREFIX = os.getenv('PLAZAPANEL_DB_PREFIX', 'pp')

# Phase 9 MariaDB provisioning controls.
# Requires PLAZAPANEL_PROVISIONING_ENABLED=True and this flag set True.
PLAZAPANEL_DB_PROVISIONING_ENABLED = env_bool('PLAZAPANEL_DB_PROVISIONING_ENABLED', False)
PLAZAPANEL_MARIADB_ADMIN_USER = os.getenv('PLAZAPANEL_MARIADB_ADMIN_USER', '')
PLAZAPANEL_MARIADB_ADMIN_PASSWORD = os.getenv('PLAZAPANEL_MARIADB_ADMIN_PASSWORD', '')
PLAZAPANEL_MARIADB_HOST = os.getenv('PLAZAPANEL_MARIADB_HOST', 'localhost')
PLAZAPANEL_MARIADB_PORT = os.getenv('PLAZAPANEL_MARIADB_PORT', '3306')

# Keep the local PlazaPanel test suite fast. This is active only when running
# manage.py test and does not affect development or production passwords.
if 'test' in sys.argv:
    PASSWORD_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher']

# Phase 11 SSL provisioning controls
# Requires PLAZAPANEL_PROVISIONING_ENABLED=True and this flag set True.
PLAZAPANEL_SSL_PROVISIONING_ENABLED = env_bool('PLAZAPANEL_SSL_PROVISIONING_ENABLED', False)
PLAZAPANEL_CERTBOT_EMAIL = os.getenv('PLAZAPANEL_CERTBOT_EMAIL', '')
PLAZAPANEL_CERTBOT_STAGING = env_bool('PLAZAPANEL_CERTBOT_STAGING', True)
PLAZAPANEL_CERTBOT_INCLUDE_WWW = env_bool('PLAZAPANEL_CERTBOT_INCLUDE_WWW', True)

# Phase 13 backup execution controls.
# Requires PLAZAPANEL_PROVISIONING_ENABLED=True and this flag set True.
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED = env_bool('PLAZAPANEL_BACKUP_PROVISIONING_ENABLED', False)
PLAZAPANEL_BACKUP_ROOT = os.getenv('PLAZAPANEL_BACKUP_ROOT', '/var/backups/plazapanel')

# Phase 14 command-runner safety. When True, approved commands are logged and
# reported as successful without calling subprocess.run. Use only for demonstrations.
PLAZAPANEL_COMMAND_DRY_RUN = env_bool('PLAZAPANEL_COMMAND_DRY_RUN', False)

# Phase 17: paths that must not be exposed directly by the web server.
PLAZAPANEL_PROTECTED_PATHS = [
    PLAZAPANEL_BACKUP_ROOT,
    str(BASE_DIR / 'db.sqlite3'),
    str(BASE_DIR / '.env'),
]

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{levelname}] {asctime} {name}: {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': os.getenv('LOG_LEVEL', 'INFO'),
    },
}


# Phase 34: production static files through WhiteNoise.
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

USE_X_FORWARDED_HOST = True

PLAZAPANEL_DJANGO_QUEUE = os.getenv('PLAZAPANEL_DJANGO_QUEUE', '/opt/plazapanel/deployment-queue')
