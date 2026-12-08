from pathlib import Path
import os
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse, NoReverseMatch

from core.version import (
    PLAZAPANEL_VERSION,
    PLAZAPANEL_PHASE,
    PLAZAPANEL_STAGE,
    PLAZAPANEL_BUILD,
)


RECOMMENDED_GROUPS = [
    "PlazaPanel Admin",
    "PlazaPanel Staff",
    "PlazaPanel Client",
]


class Command(BaseCommand):
    help = "Audit Phase 49 client portal enforcement readiness without changing live access unless --create-groups is used."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Fail when required checks fail.")
        parser.add_argument(
            "--create-groups",
            action="store_true",
            help="Create recommended PlazaPanel role groups. Does not assign users.",
        )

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
        create_groups = options["create_groups"]

        self.stdout.write("\nPlazaPanel Phase 49 Client Portal Enforcement Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_helpers()
        self.check_groups(create_groups=create_groups)
        self.check_urls()
        self.check_owned_models()
        self.check_view_enforcement()
        self.check_tasklog_visibility()
        self.check_security_settings()

        self.stdout.write("\nSafety reminder")
        self.stdout.write(
            "Phase 49 installs enforcement helpers and audit/readiness tooling. "
            "It does not assign users to groups, rewrite all live views, or remove existing admin access."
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
            raise CommandError("Phase 49 client portal enforcement audit failed.")

        self.stdout.write(self.style.SUCCESS("Phase 49 client portal enforcement audit completed."))

    def check_assets(self):
        required = [
            "docs/PHASE49_CLIENT_PORTAL_ENFORCEMENT.md",
            "PHASE49_NOTES.md",
            "scripts/phase49_enforcement_readiness.sh",
            "scripts/phase49_permission_groups_snapshot.sh",
            "permissions/CLIENT_PORTAL_ENFORCEMENT_MATRIX.md",
            "permissions/VIEW_ENFORCEMENT_SNIPPETS.md",
            "permissions/enforcement.py",
            "clientportal/access.py",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 49 asset {rel}", path.exists(), str(path), required=True)
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 49 script executable {rel}", os.access(path, os.X_OK), str(path), required=True)

    def check_helpers(self):
        try:
            import permissions.enforcement as enforcement
            self.ok("permissions.enforcement import", "permissions.enforcement")
            for name in [
                "is_panel_admin",
                "is_panel_staff",
                "is_panel_client",
                "filter_queryset_for_user",
                "user_can_access_object",
                "user_can_perform_destructive_action",
            ]:
                self.expect(f"enforcement helper {name}", hasattr(enforcement, name), name, required=True)
        except Exception as exc:
            self.fail("permissions.enforcement import", str(exc))

        try:
            import clientportal.access as access
            self.ok("clientportal.access import", "clientportal.access")
            self.expect("clientportal access exposes filter_queryset_for_user", hasattr(access, "filter_queryset_for_user"), required=True)
        except Exception as exc:
            self.fail("clientportal.access import", str(exc))

    def check_groups(self, create_groups=False):
        for group_name in RECOMMENDED_GROUPS:
            if create_groups:
                group, created = Group.objects.get_or_create(name=group_name)
                self.ok(f"Recommended group exists {group_name}", "created" if created else "already exists")
            else:
                self.expect(
                    f"Recommended group exists {group_name}",
                    Group.objects.filter(name=group_name).exists(),
                    "run audit with --create-groups when ready",
                    required=False,
                )

        User = get_user_model()
        self.ok("Existing users", str(User.objects.count()))
        self.ok("Existing groups", str(Group.objects.count()))
        self.ok("Permission records", str(Permission.objects.count()))

    def check_urls(self):
        required = [
            "websites:index",
            "databases:index",
            "sslmanager:index",
            "backups:index",
            "tasklog:index",
            "clientportal:index",
            "accounts:login",
        ]
        optional = [
            "clientportal:dashboard",
            "accounts:dashboard",
        ]
        for name in required:
            try:
                reverse(name)
                self.ok(f"URL {name} resolves", name)
            except NoReverseMatch as exc:
                self.fail(f"URL {name} resolves", str(exc))

        for name in optional:
            try:
                reverse(name)
                self.ok(f"Optional URL {name} resolves", name)
            except NoReverseMatch as exc:
                self.warn(f"Optional URL not yet available {name}", str(exc))

    def check_owned_models(self):
        model_specs = [
            ("websites.models", "Website", ["created_by", "domain", "document_root"]),
            ("databases.models", "DatabaseAccount", ["created_by", "website", "database_name", "database_user"]),
            ("sslmanager.models", "SSLCertificate", ["created_by", "website", "domain", "status"]),
            ("backups.models", "BackupJob", ["created_by", "website", "backup_type", "status"]),
        ]

        for module_name, model_name, required_fields in model_specs:
            try:
                module = __import__(module_name, fromlist=[model_name])
                model = getattr(module, model_name)
                self.ok(f"Model import {module_name}.{model_name}")
                fields = {field.name for field in model._meta.get_fields()}
                for field in required_fields:
                    self.expect(f"{model_name} field {field}", field in fields, field, required=True)

                count = model.objects.count()
                self.ok(f"{model_name} records", str(count))
                if "created_by" in fields and count:
                    missing = model.objects.filter(created_by__isnull=True).count()
                    self.expect(
                        f"{model_name} ownership mostly populated",
                        missing == 0,
                        f"records without created_by={missing}",
                        required=False,
                    )
            except Exception as exc:
                self.fail(f"Model check {module_name}.{model_name}", str(exc))

    def check_view_enforcement(self):
        view_files = [
            "websites/views.py",
            "databases/views.py",
            "sslmanager/views.py",
            "backups/views.py",
            "tasklog/views.py",
            "serverfiles/views.py",
            "clientportal/views.py",
        ]

        ownership_tokens = [
            "filter_queryset_for_user",
            "user_can_access_object",
            "created_by",
            "is_superuser",
            "is_staff",
        ]

        for rel in view_files:
            path = self.project_root / rel
            self.expect(f"View file {rel}", path.exists(), str(path), required=(rel != "clientportal/views.py"))
            if not path.exists():
                continue
            code = path.read_text(errors="ignore")
            self.expect(
                f"{rel} has login protection indicators",
                "@login_required" in code or "LoginRequiredMixin" in code or "request.user" in code,
                "login protection check",
                required=True,
            )
            self.expect(
                f"{rel} has ownership/admin filtering indicators",
                any(token in code for token in ownership_tokens),
                "ownership/staff filtering check",
                required=False,
            )

        enforcement_code = ""
        for rel in view_files + ["permissions/enforcement.py", "clientportal/access.py"]:
            path = self.project_root / rel
            if path.exists():
                enforcement_code += "\n" + path.read_text(errors="ignore")
        for token in ["filter_queryset_for_user", "user_can_access_object", "user_can_perform_destructive_action"]:
            self.expect(f"Permission helper reference {token}", token in enforcement_code, token, required=True)

    def check_tasklog_visibility(self):
        try:
            import tasklog.models as tasklog_models
            model_names = [name for name in dir(tasklog_models) if "Log" in name or "Task" in name]
            self.expect("TaskLog-like model present", bool(model_names), ", ".join(model_names), required=False)
        except Exception as exc:
            self.warn("TaskLog model inspection skipped", str(exc))

        path = self.project_root / "tasklog/views.py"
        if path.exists():
            code = path.read_text(errors="ignore")
            self.expect(
                "TaskLog view has user/staff filtering indicator",
                "request.user" in code or "is_staff" in code or "is_superuser" in code or "created_by" in code,
                "tasklog visibility check",
                required=False,
            )

    def check_security_settings(self):
        self.expect("DEBUG disabled", not settings.DEBUG, str(settings.DEBUG), required=True)
        self.expect("Session cookie secure", getattr(settings, "SESSION_COOKIE_SECURE", False), required=True)
        self.expect("CSRF cookie secure", getattr(settings, "CSRF_COOKIE_SECURE", False), required=True)
        installed = set(getattr(settings, "INSTALLED_APPS", []))
        for app in ["django.contrib.auth", "clientportal", "accounts"]:
            self.expect(f"Installed app reference {app}", app in installed, app, required=(app == "django.contrib.auth"))
