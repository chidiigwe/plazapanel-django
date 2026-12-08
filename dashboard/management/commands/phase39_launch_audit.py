import os
import socket
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.urls import get_resolver


class Command(BaseCommand):
    help = "Run PlazaPanel Phase 39 final MVP launch audit."

    def add_arguments(self, parser):
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Return a non-zero exit code if warnings are found.",
        )
        parser.add_argument(
            "--skip-system-services",
            action="store_true",
            help="Skip systemctl-based service checks.",
        )

    def handle(self, *args, **options):
        strict = options["strict"]
        skip_services = options["skip_system_services"]

        checks = []
        warnings = []

        def ok(label, value="OK"):
            checks.append((label, "OK", value))
            self.stdout.write(self.style.SUCCESS(f"OK: {label} - {value}"))

        def warn(label, value):
            warnings.append((label, value))
            checks.append((label, "WARN", value))
            self.stdout.write(self.style.WARNING(f"WARN: {label} - {value}"))

        def fail(label, value):
            warnings.append((label, value))
            checks.append((label, "FAIL", value))
            self.stdout.write(self.style.ERROR(f"FAIL: {label} - {value}"))

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("PlazaPanel Phase 39 Final MVP Launch Audit"))
        self.stdout.write("-" * 72)

        # Version metadata
        try:
            from core import version

            ok("Version", getattr(version, "PLAZAPANEL_VERSION", "unknown"))
            ok("Phase", getattr(version, "PLAZAPANEL_PHASE", "unknown"))
            ok("Build", getattr(version, "PLAZAPANEL_BUILD", "unknown"))
        except Exception as exc:
            fail("Version metadata", str(exc))

        # Django settings
        if getattr(settings, "DEBUG", True):
            fail("DEBUG", "DEBUG is True. Production launch requires DEBUG=False.")
        else:
            ok("DEBUG", "False")

        allowed_hosts = getattr(settings, "ALLOWED_HOSTS", [])
        if not allowed_hosts:
            fail("ALLOWED_HOSTS", "No allowed hosts configured.")
        else:
            ok("ALLOWED_HOSTS", ", ".join(allowed_hosts))

        csrf_origins = getattr(settings, "CSRF_TRUSTED_ORIGINS", [])
        if not csrf_origins:
            warn("CSRF_TRUSTED_ORIGINS", "No trusted origins configured.")
        else:
            ok("CSRF_TRUSTED_ORIGINS", ", ".join(csrf_origins))

        # Security settings
        security_expectations = {
            "SECURE_SSL_REDIRECT": True,
            "SESSION_COOKIE_SECURE": True,
            "CSRF_COOKIE_SECURE": True,
            "SECURE_CONTENT_TYPE_NOSNIFF": True,
        }
        for name, expected in security_expectations.items():
            actual = getattr(settings, name, None)
            if actual == expected:
                ok(name, str(actual))
            else:
                fail(name, f"Expected {expected}, got {actual}")

        hsts = getattr(settings, "SECURE_HSTS_SECONDS", 0)
        if hsts and hsts >= 31536000:
            ok("SECURE_HSTS_SECONDS", str(hsts))
        else:
            warn("SECURE_HSTS_SECONDS", f"Recommended >=31536000, got {hsts}")

        # Paths
        project_root = Path(settings.BASE_DIR).resolve()
        ok("Project root", str(project_root))

        static_root = Path(getattr(settings, "STATIC_ROOT", project_root / "staticfiles")).resolve()
        if static_root.exists():
            ok("STATIC_ROOT", str(static_root))
        else:
            warn("STATIC_ROOT", f"Does not exist yet: {static_root}")

        backup_root = Path(getattr(settings, "PLAZAPANEL_BACKUP_ROOT", "/var/backups/plazapanel")).resolve()
        if backup_root.exists():
            ok("PLAZAPANEL_BACKUP_ROOT", str(backup_root))
        else:
            warn("PLAZAPANEL_BACKUP_ROOT", f"Does not exist yet: {backup_root}")

        web_root = Path(getattr(settings, "PLAZAPANEL_WEB_ROOT", "/var/www/plazapanel")).resolve()
        if web_root.exists():
            ok("PLAZAPANEL_WEB_ROOT", str(web_root))
        else:
            warn("PLAZAPANEL_WEB_ROOT", f"Does not exist yet: {web_root}")

        # Provisioning flags
        prov = getattr(settings, "PLAZAPANEL_PROVISIONING_ENABLED", False)
        backup_prov = getattr(settings, "PLAZAPANEL_BACKUP_PROVISIONING_ENABLED", False)
        ssl_prov = getattr(settings, "PLAZAPANEL_SSL_PROVISIONING_ENABLED", False)
        db_prov = getattr(settings, "PLAZAPANEL_DB_PROVISIONING_ENABLED", False)

        ok("PLAZAPANEL_PROVISIONING_ENABLED", str(prov))
        ok("PLAZAPANEL_BACKUP_PROVISIONING_ENABLED", str(backup_prov))
        ok("PLAZAPANEL_SSL_PROVISIONING_ENABLED", str(ssl_prov))
        ok("PLAZAPANEL_DB_PROVISIONING_ENABLED", str(db_prov))

        # URL audit
        expected_names = [
            "websites:index",
            "databases:index",
            "sslmanager:index",
            "backups:index",
            "tasklog:index",
            "serverfiles:browser",
        ]
        resolver = get_resolver()
        reverse_names = {name for name in resolver.reverse_dict.keys() if isinstance(name, str)}
        # Namespaced names do not always appear directly in reverse_dict, so use reverse import.
        from django.urls import reverse, NoReverseMatch

        for name in expected_names:
            try:
                reverse(name)
                ok(f"URL {name}", "resolves")
            except NoReverseMatch:
                warn(f"URL {name}", "does not resolve; verify app namespace or URL name")

        # App/model smoke checks
        try:
            from backups.models import BackupJob
            from websites.models import Website
            from databases.models import DatabaseAccount
            from sslmanager.models import SSLCertificate
            from tasklog.models import ServerTask

            ok("Website records", str(Website.objects.count()))
            ok("Database records", str(DatabaseAccount.objects.count()))
            ok("SSL certificate records", str(SSLCertificate.objects.count()))
            ok("Backup records", str(BackupJob.objects.count()))
            ok("Task log records", str(ServerTask.objects.count()))
        except Exception as exc:
            fail("Model smoke checks", str(exc))

        # System services
        if not skip_services:
            for service in ["plazapanel", "nginx", "mariadb", "php8.3-fpm"]:
                try:
                    result = subprocess.run(
                        ["systemctl", "is-active", service],
                        check=False,
                        capture_output=True,
                        text=True,
                        timeout=5,
                    )
                    status = (result.stdout or result.stderr).strip()
                    if status == "active":
                        ok(f"Service {service}", status)
                    else:
                        warn(f"Service {service}", status or "unknown")
                except Exception as exc:
                    warn(f"Service {service}", str(exc))

            # Apache may be intentionally inactive inside the PlazaPanel container.
            try:
                result = subprocess.run(
                    ["systemctl", "is-active", "apache2"],
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                status = (result.stdout or result.stderr).strip()
                if status == "active":
                    warn("Service apache2", "active inside container; verify this is intentional")
                else:
                    ok("Service apache2", status or "inactive")
            except Exception as exc:
                warn("Service apache2", str(exc))

        # Database migration plan
        try:
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING("Migration plan"))
            call_command("migrate", "--plan", verbosity=1)
            ok("Migration plan", "command completed")
        except Exception as exc:
            fail("Migration plan", str(exc))

        # Scanner hardening note
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("External proxy hardening reminder"))
        self.stdout.write(
            "Apache/Nginx public proxy hardening must be checked on the host if PlazaPanel is behind LXC. "
            "Expected blocked paths include /.env, /.git/config, /wp-login.php, and /xmlrpc.php."
        )

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("Summary"))
        self.stdout.write(f"Checks completed: {len(checks)}")
        self.stdout.write(f"Warnings/failures: {len(warnings)}")

        if warnings:
            for label, value in warnings:
                self.stdout.write(self.style.WARNING(f"- {label}: {value}"))

        if strict and warnings:
            raise SystemExit(1)

        self.stdout.write(self.style.SUCCESS("Phase 39 audit completed."))
