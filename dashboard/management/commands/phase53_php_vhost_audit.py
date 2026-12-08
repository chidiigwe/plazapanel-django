from pathlib import Path
import os
import shutil
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD
from websites.models import Website
from websites.php_versions import php_fpm_socket, safe_php_version
from websites.php_vhost import find_vhost_files, extract_php_socket_from_vhost


class Command(BaseCommand):
    help = "Audit Phase 53 PHP vhost rebuild wiring."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.project_root = Path.cwd()
        self.checks = 0
        self.warnings = []
        self.failures = []

    def ok(self, label, detail=""):
        self.checks += 1
        self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {detail}" if detail else "")))

    def warn(self, label, detail=""):
        self.checks += 1
        self.warnings.append(f"{label}: {detail}" if detail else label)
        self.stdout.write(self.style.WARNING(f"WARN: {label}" + (f": {detail}" if detail else "")))

    def fail(self, label, detail=""):
        self.checks += 1
        self.failures.append(f"{label}: {detail}" if detail else label)
        self.stdout.write(self.style.ERROR(f"FAIL: {label}" + (f": {detail}" if detail else "")))

    def expect(self, label, condition, detail="", required=True):
        if condition:
            self.ok(label, detail)
        elif required:
            self.fail(label, detail)
        else:
            self.warn(label, detail)

    def handle(self, *args, **options):
        strict = options["strict"]
        self.stdout.write("\nPlazaPanel Phase 53 PHP Vhost Rebuild Wiring Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD)

        self.check_assets()
        self.check_imports()
        self.check_websites()
        self.check_nginx()
        self.check_security()

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")
        for item in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {item}"))
        for item in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {item}"))

        if strict and self.failures:
            raise CommandError("Phase 53 PHP vhost audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 53 PHP vhost audit completed."))

    def check_assets(self):
        for rel in [
            "docs/PHASE53_PHP_VHOST_REBUILD_WIRING.md",
            "PHASE53_NOTES.md",
            "websites/php_vhost.py",
            "dashboard/management/commands/apply_php_version.py",
            "dashboard/management/commands/phase53_php_vhost_audit.py",
            "scripts/phase53_php_vhost_snapshot.sh",
            "scripts/phase53_php_vhost_readiness.sh",
        ]:
            path = self.project_root / rel
            self.expect(f"Phase 53 asset {rel}", path.exists(), str(path))
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 53 script executable {rel}", os.access(path, os.X_OK), str(path))

    def check_imports(self):
        try:
            import websites.php_vhost as php_vhost
            self.ok("Import websites.php_vhost")
            for name in ["find_vhost_files", "apply_php_version_to_vhost", "extract_php_socket_from_vhost", "replace_php_socket_in_text"]:
                self.expect(f"PHP vhost helper {name}", hasattr(php_vhost, name), name)
        except Exception as exc:
            self.fail("Import websites.php_vhost", str(exc))

    def check_websites(self):
        websites = Website.objects.all().order_by("domain")
        self.ok("Website records", str(websites.count()))
        for website in websites:
            selected = safe_php_version(getattr(website, "php_version", None))
            expected_socket = php_fpm_socket(selected)
            self.expect(f"{website.domain} selected PHP socket exists", Path(expected_socket).exists(), expected_socket, required=True)
            files = find_vhost_files(website.domain)
            self.expect(f"{website.domain} vhost file found", bool(files), ", ".join(str(f) for f in files), required=False)
            sockets = extract_php_socket_from_vhost(website.domain)
            if sockets:
                self.expect(
                    f"{website.domain} vhost socket matches selected PHP",
                    expected_socket in sockets,
                    f"selected={expected_socket}; found={sockets}",
                    required=False,
                )
            else:
                self.warn(f"{website.domain} vhost PHP socket not detected", "no PHP fastcgi_pass found or non-PHP site")

    def check_nginx(self):
        nginx = shutil.which("nginx")
        self.expect("nginx binary available", bool(nginx), nginx or "not found")
        if nginx:
            result = subprocess.run([nginx, "-t"], capture_output=True, text=True)
            output = ((result.stdout or "") + (result.stderr or "")).strip()
            self.expect("nginx config test", result.returncode == 0, output)

    def check_security(self):
        self.expect("DEBUG disabled", not settings.DEBUG, str(settings.DEBUG))
        self.expect("Session cookie secure", getattr(settings, "SESSION_COOKIE_SECURE", False))
        self.expect("CSRF cookie secure", getattr(settings, "CSRF_COOKIE_SECURE", False))
