from pathlib import Path
import os
import shutil
import subprocess
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit Phase 52 PHP version manager readiness."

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
        msg = f"{label}: {detail}" if detail else label
        self.warnings.append(msg)
        self.stdout.write(self.style.WARNING(f"WARN: {label}" + (f": {detail}" if detail else "")))

    def fail(self, label, detail=""):
        self.checks += 1
        msg = f"{label}: {detail}" if detail else label
        self.failures.append(msg)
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
        self.stdout.write("\nPlazaPanel Phase 52 PHP Version Manager Audit")
        self.stdout.write("-" * 72)
        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD)
        self.check_assets()
        self.check_php_helpers()
        self.check_php_runtime()
        self.check_website_support()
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
            raise CommandError("Phase 52 PHP version audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 52 PHP version audit completed."))

    def check_assets(self):
        for rel in ["docs/PHASE52_PHP_VERSION_MANAGER.md", "PHASE52_NOTES.md", "websites/php_versions.py", "scripts/phase52_php_versions_snapshot.sh", "scripts/phase52_php_version_readiness.sh"]:
            path = self.project_root / rel
            self.expect(f"Phase 52 asset {rel}", path.exists(), str(path))
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 52 script executable {rel}", os.access(path, os.X_OK), str(path))

    def check_php_helpers(self):
        try:
            import websites.php_versions as phpv
            self.ok("Import websites.php_versions")
            for name in ["installed_php_versions", "php_fpm_socket", "php_version_choices", "safe_php_version", "validate_php_version_or_error", "replace_php_socket", "reload_nginx_if_valid"]:
                self.expect(f"PHP helper {name}", hasattr(phpv, name), name)
        except Exception as exc:
            self.fail("Import websites.php_versions", str(exc))

    def check_php_runtime(self):
        run_php = Path("/run/php")
        self.expect("/run/php exists", run_php.exists(), str(run_php))
        sockets = sorted(run_php.glob("php*-fpm.sock")) if run_php.exists() else []
        self.expect("At least one PHP-FPM socket detected", bool(sockets), ", ".join(str(s) for s in sockets))
        for version in ["8.1", "8.2", "8.3", "8.4"]:
            socket = run_php / f"php{version}-fpm.sock"
            self.expect(f"PHP {version} FPM socket", socket.exists(), str(socket), required=(version == "8.3"))

    def check_website_support(self):
        try:
            from websites.models import Website
            fields = {f.name for f in Website._meta.get_fields()}
            self.expect("Website field php_version", "php_version" in fields, "php_version")
            if "php_version" in fields:
                self.ok("Website php_version sample", str(list(Website.objects.values_list("domain", "php_version")[:10])))
        except Exception as exc:
            self.fail("Website model php_version check", str(exc))
        for rel in ["websites/forms.py", "websites/views.py", "websites/deployment.py"]:
            path = self.project_root / rel
            self.expect(f"Support file {rel}", path.exists(), str(path), required=(rel != "websites/deployment.py"))
            if path.exists():
                code = path.read_text(errors="ignore")
                self.expect(f"{rel} references PHP version support", "php_version" in code or "php_fpm_socket" in code or "php_versions" in code, rel, required=(rel != "websites/forms.py"))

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
