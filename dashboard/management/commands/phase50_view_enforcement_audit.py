from pathlib import Path
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse, NoReverseMatch

from core.version import (
    PLAZAPANEL_VERSION,
    PLAZAPANEL_PHASE,
    PLAZAPANEL_STAGE,
    PLAZAPANEL_BUILD,
)


class Command(BaseCommand):
    help = "Audit Phase 50 client portal view enforcement wiring."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Fail when required checks fail.")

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
        message = f"{label}: {detail}" if detail else label
        self.warnings.append(message)
        self.stdout.write(self.style.WARNING(f"WARN: {label}" + (f": {detail}" if detail else "")))

    def fail(self, label, detail=""):
        self.checks += 1
        message = f"{label}: {detail}" if detail else label
        self.failures.append(message)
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

        self.stdout.write("\nPlazaPanel Phase 50 Client Portal View Enforcement Wiring Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_imports()
        self.check_routes()
        self.check_template()
        self.check_view_code()
        self.check_groups_and_security()

        self.stdout.write("\nSafety reminder")
        self.stdout.write(
            "Phase 50 wires dashboard routes and reusable view-enforcement helpers. "
            "It does not remove admin access or automatically assign users to roles."
        )

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")
        for warning in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {warning}"))
        for failure in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {failure}"))

        if strict and self.failures:
            raise CommandError("Phase 50 view enforcement audit failed.")

        self.stdout.write(self.style.SUCCESS("Phase 50 view enforcement audit completed."))

    def check_assets(self):
        required = [
            "docs/PHASE50_CLIENT_PORTAL_VIEW_ENFORCEMENT.md",
            "PHASE50_NOTES.md",
            "permissions/viewmixins.py",
            "permissions/VIEW_WIRING_POLICY.md",
            "clientportal/views.py",
            "clientportal/urls.py",
            "clientportal/access.py",
            "accounts/views.py",
            "accounts/urls.py",
            "templates/clientportal/dashboard.html",
            "scripts/phase50_view_enforcement_readiness.sh",
            "scripts/phase50_route_snapshot.sh",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 50 asset {rel}", path.exists(), str(path), required=True)
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 50 script executable {rel}", os.access(path, os.X_OK), str(path), required=True)

    def check_imports(self):
        modules = [
            "permissions.enforcement",
            "permissions.viewmixins",
            "clientportal.access",
            "clientportal.views",
            "accounts.views",
        ]
        for module_name in modules:
            try:
                __import__(module_name)
                self.ok(f"Import {module_name}", module_name)
            except Exception as exc:
                self.fail(f"Import {module_name}", str(exc))

    def check_routes(self):
        required = [
            "clientportal:index",
            "clientportal:dashboard",
            "accounts:dashboard",
            "accounts:login",
        ]
        for name in required:
            try:
                reverse(name)
                self.ok(f"URL {name} resolves", name)
            except NoReverseMatch as exc:
                self.fail(f"URL {name} resolves", str(exc))

    def check_template(self):
        path = self.project_root / "templates/clientportal/dashboard.html"
        if not path.exists():
            self.fail("Client dashboard template exists", str(path))
            return
        code = path.read_text(errors="ignore")
        for token in ["websites", "databases", "ssl_certificates", "backups"]:
            self.expect(f"Dashboard template references {token}", token in code, token, required=True)

    def check_view_code(self):
        checks = {
            "clientportal/views.py": [
                "login_required",
                "filter_queryset_for_user",
                "Website",
                "DatabaseAccount",
                "SSLCertificate",
                "BackupJob",
            ],
            "permissions/viewmixins.py": [
                "require_panel_staff",
                "require_panel_admin",
                "get_owned_or_staff_404",
                "protect_object_access",
                "protect_destructive_action",
            ],
            "accounts/views.py": [
                "login_required",
                "clientportal:dashboard",
            ],
        }
        for rel, tokens in checks.items():
            path = self.project_root / rel
            self.expect(f"Code file {rel}", path.exists(), str(path), required=True)
            if not path.exists():
                continue
            code = path.read_text(errors="ignore")
            for token in tokens:
                self.expect(f"{rel} references {token}", token in code, token, required=True)

    def check_groups_and_security(self):
        try:
            from django.contrib.auth.models import Group
            for group_name in ["PlazaPanel Admin", "PlazaPanel Staff", "PlazaPanel Client"]:
                self.expect(
                    f"Recommended group exists {group_name}",
                    Group.objects.filter(name=group_name).exists(),
                    group_name,
                    required=False,
                )
        except Exception as exc:
            self.warn("Group inspection skipped", str(exc))

        installed = set(getattr(settings, "INSTALLED_APPS", []))
        for app in ["clientportal", "accounts", "django.contrib.auth"]:
            self.expect(f"Installed app reference {app}", app in installed, app, required=(app == "django.contrib.auth"))

        self.expect("DEBUG disabled", not settings.DEBUG, str(settings.DEBUG), required=True)
        self.expect("Session cookie secure", getattr(settings, "SESSION_COOKIE_SECURE", False), required=True)
        self.expect("CSRF cookie secure", getattr(settings, "CSRF_COOKIE_SECURE", False), required=True)
