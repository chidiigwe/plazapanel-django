from pathlib import Path
import os
import shutil
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse, NoReverseMatch

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit Phase 55 PHP version form apply workflow."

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
        self.stdout.write("\nPlazaPanel Phase 55 PHP Version Form Apply Workflow Audit")
        self.stdout.write("-" * 72)

        self.expect("Version", PLAZAPANEL_VERSION == "0.1.0-mvp-rc39", PLAZAPANEL_VERSION)
        self.expect("Phase", PLAZAPANEL_PHASE == "Phase 55", PLAZAPANEL_PHASE)
        self.expect("Stage", "PHP Version Form Apply Workflow" in str(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE)
        self.expect("Build", "Phase 55" in str(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD)

        self.check_assets()
        self.check_imports()
        self.check_form()
        self.check_views_urls_templates()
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
            raise CommandError("Phase 55 PHP form workflow audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 55 PHP form workflow audit completed."))

    def check_assets(self):
        for rel in [
            "docs/PHASE55_PHP_VERSION_FORM_APPLY_WORKFLOW.md",
            "PHASE55_NOTES.md",
            "websites/php_form_workflow.py",
            "dashboard/management/commands/phase55_php_form_workflow_audit.py",
            "scripts/phase55_php_form_readiness.sh",
            "scripts/phase55_php_form_snapshot.sh",
        ]:
            path = self.project_root / rel
            self.expect(f"Phase 55 asset {rel}", path.exists(), str(path))
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 55 script executable {rel}", os.access(path, os.X_OK), str(path))

    def check_imports(self):
        try:
            import websites.php_form_workflow as workflow
            self.ok("Import websites.php_form_workflow")
            for name in ["get_php_form_choices", "php_socket_status_for_website", "request_wants_save_and_apply"]:
                self.expect(f"PHP form helper {name}", hasattr(workflow, name), name)
        except Exception as exc:
            self.fail("Import websites.php_form_workflow", str(exc))

    def check_form(self):
        path = self.project_root / "websites/forms.py"
        self.expect("websites/forms.py exists", path.exists(), str(path))
        if path.exists():
            code = path.read_text(errors="ignore")
            self.expect("Website form includes php_version", "php_version" in code, "php_version")
            self.expect("Website form references PHP choices/workflow", "php_version_choices" in code or "get_php_form_choices" in code or "php_versions" in code, "PHP choices", required=False)

    def check_views_urls_templates(self):
        views = self.project_root / "websites/views.py"
        urls = self.project_root / "websites/urls.py"
        templates_dir = self.project_root / "templates/websites"

        self.expect("websites/views.py exists", views.exists(), str(views))
        self.expect("websites/urls.py exists", urls.exists(), str(urls))
        self.expect("templates/websites exists", templates_dir.exists(), str(templates_dir))

        view_code = views.read_text(errors="ignore") if views.exists() else ""
        url_code = urls.read_text(errors="ignore") if urls.exists() else ""
        template_code = ""
        if templates_dir.exists():
            for path in templates_dir.glob("*.html"):
                template_code += "\n" + path.read_text(errors="ignore")

        self.expect("Views reference save/apply workflow", "request_wants_save_and_apply" in view_code or "_save_apply_php" in view_code or "apply_php_version_for_website" in view_code, "save/apply workflow", required=False)
        self.expect("URLs expose apply PHP action", "apply_php_version" in url_code or "apply-php-version" in url_code, "apply_php_version", required=False)
        self.expect("Templates show PHP apply control", "Save & Apply PHP Version" in template_code or "Apply PHP Version" in template_code or "_save_apply_php" in template_code, "apply button", required=False)

        try:
            reverse("websites:index")
            self.ok("URL websites:index resolves", "websites:index")
        except NoReverseMatch as exc:
            self.fail("URL websites:index resolves", str(exc))

        try:
            reverse("websites:apply_php_version", args=[1])
            self.ok("URL websites:apply_php_version resolves", "websites:apply_php_version")
        except NoReverseMatch as exc:
            self.warn("URL websites:apply_php_version not available yet", str(exc))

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
