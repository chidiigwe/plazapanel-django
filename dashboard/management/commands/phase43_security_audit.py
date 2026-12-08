from pathlib import Path
import os
import stat
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit PlazaPanel Phase 43 production security hardening assets and current safety posture."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit non-zero on failures.")

    def handle(self, *args, **options):
        strict = options.get("strict")
        failures = []
        warnings = []
        checks = 0

        def ok(label, value=""):
            nonlocal checks
            checks += 1
            self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {value}" if value != "" else "")))

        def warn(label, value=""):
            nonlocal checks
            checks += 1
            warnings.append(f"{label}: {value}" if value else label)
            self.stdout.write(self.style.WARNING(f"WARN: {label}" + (f" - {value}" if value != "" else "")))

        def fail(label, value=""):
            nonlocal checks
            checks += 1
            failures.append(f"{label}: {value}" if value else label)
            self.stdout.write(self.style.ERROR(f"FAIL: {label}" + (f": {value}" if value != "" else "")))

        self.stdout.write("\nPlazaPanel Phase 43 Production Security Hardening Audit")
        self.stdout.write("-" * 72)

        if PLAZAPANEL_VERSION:
            ok("Version metadata present", PLAZAPANEL_VERSION)
        else:
            fail("Version metadata present", PLAZAPANEL_VERSION)

        if PLAZAPANEL_PHASE:
            ok("Phase metadata present", PLAZAPANEL_PHASE)
        else:
            fail("Phase metadata present", PLAZAPANEL_PHASE)

        if PLAZAPANEL_BUILD:
            ok("Build metadata present", PLAZAPANEL_BUILD)
        else:
            fail("Build metadata present", PLAZAPANEL_BUILD)

        project_root = Path.cwd()
        required_assets = [
            "docs/PHASE43_PRODUCTION_SECURITY_HARDENING.md",
            "PHASE43_NOTES.md",
            "scripts/phase43_security_readiness.sh",
            "scripts/phase43_permissions_snapshot.sh",
            "security/PLAZAPANEL_SUDOERS_DRAFT",
            "security/fail2ban_plazapanel.conf.example",
        ]
        for rel in required_assets:
            p = project_root / rel
            if p.exists():
                ok(f"Security asset {rel}", str(p))
            else:
                fail(f"Security asset missing {rel}", str(p))

        executable_scripts = [
            project_root / "scripts/phase43_security_readiness.sh",
            project_root / "scripts/phase43_permissions_snapshot.sh",
        ]
        for script in executable_scripts:
            if script.exists() and os.access(script, os.X_OK):
                ok("Security script executable", str(script))
            else:
                fail("Security script not executable", str(script))

        # Core Django security posture already used by the live MVP.
        security_settings = [
            ("DEBUG disabled", not bool(getattr(settings, "DEBUG", True))),
            ("SECURE_SSL_REDIRECT enabled", bool(getattr(settings, "SECURE_SSL_REDIRECT", False))),
            ("SESSION_COOKIE_SECURE enabled", bool(getattr(settings, "SESSION_COOKIE_SECURE", False))),
            ("CSRF_COOKIE_SECURE enabled", bool(getattr(settings, "CSRF_COOKIE_SECURE", False))),
            ("SECURE_CONTENT_TYPE_NOSNIFF enabled", bool(getattr(settings, "SECURE_CONTENT_TYPE_NOSNIFF", False))),
            ("X_FRAME_OPTIONS DENY", getattr(settings, "X_FRAME_OPTIONS", "") == "DENY"),
        ]
        for label, condition in security_settings:
            if condition:
                ok(label)
            else:
                fail(label)

        allowed_hosts = getattr(settings, "ALLOWED_HOSTS", [])
        if allowed_hosts:
            ok("ALLOWED_HOSTS configured", ", ".join(allowed_hosts))
        else:
            fail("ALLOWED_HOSTS configured", allowed_hosts)

        csrf = getattr(settings, "CSRF_TRUSTED_ORIGINS", [])
        if csrf:
            ok("CSRF_TRUSTED_ORIGINS configured", ", ".join(csrf))
        else:
            warn("CSRF_TRUSTED_ORIGINS empty", "Required when using HTTPS behind a proxy")

        # File and path posture checks.
        env_file = project_root / ".env"
        if env_file.exists():
            mode = stat.S_IMODE(env_file.stat().st_mode)
            ok("Environment file present", f"{env_file} mode={oct(mode)}")
            if mode & stat.S_IROTH:
                warn(".env is world-readable", f"mode={oct(mode)}; recommend chmod 640 or 600 after confirming service access")
            else:
                ok(".env is not world-readable", oct(mode))
        else:
            warn("Environment file not found", str(env_file))

        backup_root = Path(getattr(settings, "PLAZAPANEL_BACKUP_ROOT", "/var/backups/plazapanel"))
        web_root = Path(getattr(settings, "PLAZAPANEL_WEB_ROOT", "/var/www/plazapanel"))
        for label, p in [("Backup root", backup_root), ("Web root", web_root)]:
            if p.exists():
                ok(label, str(p))
            else:
                warn(f"{label} missing", str(p))

        # Service state and service-user note. Phase 43 installs audit/draft only; it does not migrate service users.
        service_file = Path("/etc/systemd/system/plazapanel.service")
        if service_file.exists():
            text = service_file.read_text(errors="ignore")
            ok("systemd service file", str(service_file))
            if "User=" in text:
                ok("systemd service declares User=", "dedicated service user configured")
            else:
                ok("systemd service user migration pending", "audit-only phase; sudo policy draft installed")
        else:
            fail("systemd service file missing", str(service_file))

        for service in ["plazapanel", "nginx", "mariadb", "php8.3-fpm"]:
            result = subprocess.run(["systemctl", "is-active", service], capture_output=True, text=True)
            if result.stdout.strip() == "active":
                ok(f"Service {service} active", "active")
            else:
                fail(f"Service {service} active", result.stdout.strip() or result.stderr.strip())

        # The public proxy lives on the LXC host in Chidi's current deployment.
        self.stdout.write("\nSecurity hardening reminder")
        self.stdout.write("Phase 43 installs security audit tooling and draft policies. It does not automatically change the service user, sudoers policy, or firewall. Those changes should be tested in a clean container first.")

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {checks}")
        self.stdout.write(f"Warnings: {len(warnings)}")
        self.stdout.write(f"Failures: {len(failures)}")
        for item in warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {item}"))
        for item in failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {item}"))

        if failures and strict:
            raise CommandError("Phase 43 security audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 43 security hardening audit completed."))
