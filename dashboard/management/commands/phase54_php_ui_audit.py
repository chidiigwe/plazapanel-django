from pathlib import Path
import os
import shutil
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse, NoReverseMatch

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit Phase 54 PHP version UI/action wiring."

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
        self.stdout.write("\nPlazaPanel Phase 54 PHP Version UI Button Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD)

        self.check_assets()
        self.check_imports()
        self.check_command()
        self.check_view_wiring()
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
            raise CommandError("Phase 54 PHP UI audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 54 PHP UI audit completed."))

    def check_assets(self):
        for rel in [
            "docs/PHASE54_PHP_VERSION_UI_BUTTON.md",
            "PHASE54_NOTES.md",
            "websites/php_actions.py",
            "dashboard/management/commands/apply_php_version.py",
            "dashboard/management/commands/phase54_php_ui_audit.py",
            "scripts/phase54_php_ui_readiness.sh",
            "scripts/phase54_php_apply_all_safe.sh",
        ]:
            path = self.project_root / rel
            self.expect(f"Phase 54 asset {rel}", path.exists(), str(path))
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 54 script executable {rel}", os.access(path, os.X_OK), str(path))

    def check_imports(self):
        try:
            import websites.php_actions as actions
            self.ok("Import websites.php_actions")
            for name in ["apply_php_version_for_website", "log_php_version_action"]:
                self.expect(f"PHP action helper {name}", hasattr(actions, name), name)
        except Exception as exc:
            self.fail("Import websites.php_actions", str(exc))

    def check_command(self):
        path = self.project_root / "dashboard/management/commands/apply_php_version.py"
        code = path.read_text(errors="ignore") if path.exists() else ""
        self.expect("apply_php_version supports --skip-missing", "--skip-missing" in code, "--skip-missing")
        self.expect("apply_php_version supports --dry-run", "--dry-run" in code, "--dry-run")
        self.expect("apply_php_version supports --all", "--all" in code, "--all")

    def check_view_wiring(self):
        views = self.project_root / "websites/views.py"
        urls = self.project_root / "websites/urls.py"
        self.expect("websites/views.py exists", views.exists(), str(views))
        self.expect("websites/urls.py exists", urls.exists(), str(urls))

        view_code = views.read_text(errors="ignore") if views.exists() else ""
        url_code = urls.read_text(errors="ignore") if urls.exists() else ""

        self.expect("Website view references PHP action helper", "apply_php_version_for_website" in view_code or "apply_php_version_to_vhost" in view_code, "apply helper", required=False)
        self.expect("Website URL has apply PHP action route", "apply_php" in url_code or "apply-php-version" in url_code, "apply PHP URL", required=False)

        try:
            reverse("websites:index")
            self.ok("URL websites:index resolves", "websites:index")
        except NoReverseMatch as exc:
            self.fail("URL websites:index resolves", str(exc))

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
