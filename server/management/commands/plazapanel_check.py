from django.conf import settings
from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_RELEASE_STAGE, PLAZAPANEL_PHASE
from django.core.management.base import BaseCommand

from server.services import get_server_metrics, get_service_statuses, get_plazapanel_service_status


class Command(BaseCommand):
    help = "Print a PlazaPanel deployment health and hardening check."

    def add_arguments(self, parser):
        parser.add_argument(
            '--strict',
            action='store_true',
            help='Exit with a non-zero status if production hardening checks fail.',
        )

    def handle(self, *args, **options):
        metrics = get_server_metrics()
        services = get_service_statuses()
        panel_service = get_plazapanel_service_status()
        failures = []
        warnings = []

        self.stdout.write(self.style.SUCCESS("PlazaPanel health check"))
        self.stdout.write(f"Version: {PLAZAPANEL_VERSION}")
        self.stdout.write(f"Release stage: {PLAZAPANEL_RELEASE_STAGE}")
        self.stdout.write(f"Phase: {PLAZAPANEL_PHASE}")
        self.stdout.write(f"DEBUG: {settings.DEBUG}")
        self.stdout.write(f"ALLOWED_HOSTS: {', '.join(settings.ALLOWED_HOSTS) or '(empty)'}")
        self.stdout.write(f"CSRF_TRUSTED_ORIGINS: {', '.join(settings.CSRF_TRUSTED_ORIGINS) or '(empty)'}")
        self.stdout.write(f"Admin URL: {settings.PLAZAPANEL_ADMIN_URL}")
        self.stdout.write(f"Provisioning enabled: {settings.PLAZAPANEL_PROVISIONING_ENABLED}")
        self.stdout.write(f"Web root: {settings.PLAZAPANEL_WEB_ROOT}")
        self.stdout.write(f"PlazaPanel service: {panel_service.status} ({panel_service.unit})")
        self.stdout.write("")

        if not settings.DEBUG:
            if settings.SECRET_KEY in ('dev-only-change-me', 'change-this-secret-key-before-production', 'replace-with-a-long-random-secret-key'):
                failures.append('SECRET_KEY still uses a placeholder value.')
            if not settings.ALLOWED_HOSTS or '*' in settings.ALLOWED_HOSTS:
                failures.append('ALLOWED_HOSTS must contain exact hostnames and must not use * in production.')
            if not settings.CSRF_TRUSTED_ORIGINS:
                failures.append('CSRF_TRUSTED_ORIGINS should include the panel HTTPS origin in production.')
            if settings.PLAZAPANEL_ADMIN_URL == 'admin/':
                warnings.append('PLAZAPANEL_ADMIN_URL is still admin/. Use a private route in production.')
            if not settings.SECURE_SSL_REDIRECT:
                failures.append('SECURE_SSL_REDIRECT should be True in production.')
            if not settings.SESSION_COOKIE_SECURE:
                failures.append('SESSION_COOKIE_SECURE should be True in production.')
            if not settings.CSRF_COOKIE_SECURE:
                failures.append('CSRF_COOKIE_SECURE should be True in production.')
            if settings.SECURE_HSTS_SECONDS < 3600:
                warnings.append('SECURE_HSTS_SECONDS is low. Use a longer value after HTTPS is confirmed.')
            if settings.PLAZAPANEL_PROVISIONING_ENABLED and settings.PLAZAPANEL_COMMAND_DRY_RUN:
                warnings.append('Provisioning is enabled while command dry-run is also enabled.')
        else:
            warnings.append('DEBUG=True. This is correct for local development only.')

        if panel_service.status in {'not-found', 'inactive', 'failed'}:
            warnings.append('plazapanel.service is not active. Use systemd/Gunicorn instead of runserver for live testing.')

        self.stdout.write("Server:")
        self.stdout.write(f"  Hostname: {metrics.get('hostname', 'unknown')}")
        self.stdout.write(f"  IP: {metrics.get('primary_ip', 'unknown')}")
        self.stdout.write(f"  OS: {metrics.get('os_version', 'unknown')}")
        self.stdout.write(f"  CPU: {metrics.get('cpu_percent', 'unknown')}%")
        self.stdout.write(f"  RAM: {metrics.get('memory_percent', 'unknown')}%")
        self.stdout.write(f"  Disk: {metrics.get('disk_percent', 'unknown')}%")
        self.stdout.write("")
        self.stdout.write("Services:")
        self.stdout.write(f"  {panel_service.name} ({panel_service.unit}): {panel_service.status}")
        for service in services:
            self.stdout.write(f"  {service.name} ({service.unit}): {service.status}")

        self.stdout.write("")
        self.stdout.write("Hardening:")
        hardening_items = {
            'SECURE_SSL_REDIRECT': settings.SECURE_SSL_REDIRECT,
            'SESSION_COOKIE_SECURE': settings.SESSION_COOKIE_SECURE,
            'CSRF_COOKIE_SECURE': settings.CSRF_COOKIE_SECURE,
            'SECURE_HSTS_SECONDS': settings.SECURE_HSTS_SECONDS,
            'SECURE_CONTENT_TYPE_NOSNIFF': settings.SECURE_CONTENT_TYPE_NOSNIFF,
            'X_FRAME_OPTIONS': settings.X_FRAME_OPTIONS,
        }
        for key, value in hardening_items.items():
            self.stdout.write(f"  {key}: {value}")

        if warnings:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING("Warnings:"))
            for warning in warnings:
                self.stdout.write(self.style.WARNING(f"  - {warning}"))

        if failures:
            self.stdout.write("")
            self.stdout.write(self.style.ERROR("Failures:"))
            for failure in failures:
                self.stdout.write(self.style.ERROR(f"  - {failure}"))
            if options['strict']:
                raise SystemExit(1)
        else:
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("No production hardening failures detected."))
