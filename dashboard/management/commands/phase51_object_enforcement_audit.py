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
    help = "Audit Phase 51 object-level enforcement in PlazaPanel resource views."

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

        self.stdout.write("\nPlazaPanel Phase 51 Object-Level Enforcement Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_imports()
        self.check_models()
        self.check_views()
        self.check_routes()
        self.check_security()

        self.stdout.write("\nSafety reminder")
        self.stdout.write(
            "Phase 51 adds object-level enforcement helpers and checks resource-view wiring. "
            "Review client access manually before onboarding external users."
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
            raise CommandError("Phase 51 object-level enforcement audit failed.")

        self.stdout.write(self.style.SUCCESS("Phase 51 object-level enforcement audit completed."))

    def check_assets(self):
        required = [
            "docs/PHASE51_OBJECT_LEVEL_ENFORCEMENT.md",
            "PHASE51_NOTES.md",
            "permissions/resource_access.py",
            "permissions/RESOURCE_ENFORCEMENT_POLICY.md",
            "scripts/phase51_object_enforcement_readiness.sh",
            "scripts/phase51_view_enforcement_snapshot.sh",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 51 asset {rel}", path.exists(), str(path), required=True)
            if rel.startswith("scripts/") and path.exists():
                self.expect(f"Phase 51 script executable {rel}", os.access(path, os.X_OK), str(path), required=True)

    def check_imports(self):
        modules = [
            "permissions.enforcement",
            "permissions.viewmixins",
            "permissions.resource_access",
        ]
        for module_name in modules:
            try:
                module = __import__(module_name, fromlist=["*"])
                self.ok(f"Import {module_name}", module_name)
                if module_name == "permissions.resource_access":
                    for helper in [
                        "resource_queryset_for_user",
                        "get_resource_or_403",
                        "ensure_object_access",
                        "ensure_destructive_access",
                        "ensure_backup_restore_access",
                        "ensure_server_file_access",
                    ]:
                        self.expect(f"Resource helper {helper}", hasattr(module, helper), helper, required=True)
            except Exception as exc:
                self.fail(f"Import {module_name}", str(exc))

    def check_models(self):
        model_specs = [
            ("websites.models", "Website", ["created_by", "domain", "document_root"]),
            ("databases.models", "DatabaseAccount", ["created_by", "website", "database_name", "database_user"]),
            ("sslmanager.models", "SSLCertificate", ["created_by", "website", "domain", "status"]),
            ("backups.models", "BackupJob", ["created_by", "website", "backup_type", "status"]),
        ]
        for module_name, model_name, fields_required in model_specs:
            try:
                module = __import__(module_name, fromlist=[model_name])
                model = getattr(module, model_name)
                fields = {field.name for field in model._meta.get_fields()}
                self.ok(f"Model import {module_name}.{model_name}")
                for field in fields_required:
                    self.expect(f"{model_name} field {field}", field in fields, field, required=True)
                count = model.objects.count()
                self.ok(f"{model_name} records", str(count))
                if "created_by" in fields and count:
                    missing = model.objects.filter(created_by__isnull=True).count()
                    self.expect(f"{model_name} created_by populated", missing == 0, f"missing={missing}", required=False)
            except Exception as exc:
                self.fail(f"Model check {module_name}.{model_name}", str(exc))

    def check_views(self):
        required_view_files = [
            "websites/views.py",
            "databases/views.py",
            "sslmanager/views.py",
            "backups/views.py",
            "tasklog/views.py",
            "serverfiles/views.py",
        ]
        enforcement_tokens = [
            "resource_queryset_for_user",
            "get_resource_or_403",
            "ensure_object_access",
            "ensure_destructive_access",
            "ensure_server_file_access",
            "filter_queryset_for_user",
            "user_can_access_object",
            "user_can_perform_destructive_action",
            "created_by",
            "is_staff",
            "is_superuser",
        ]
        destructive_tokens = ["delete", "remove", "restore", "reset", "suspend", "disable"]

        for rel in required_view_files:
            path = self.project_root / rel
            self.expect(f"Resource view file {rel}", path.exists(), str(path), required=True)
            if not path.exists():
                continue
            code = path.read_text(errors="ignore")
            self.expect(
                f"{rel} has login protection",
                "@login_required" in code or "LoginRequiredMixin" in code or "request.user" in code,
                "login protection indicator",
                required=True,
            )
            self.expect(
                f"{rel} has object/role enforcement indicator",
                any(token in code for token in enforcement_tokens),
                "object enforcement indicator",
                required=True,
            )

            if any(token in code.lower() for token in destructive_tokens):
                self.expect(
                    f"{rel} has destructive-action protection indicator",
                    "ensure_destructive_access" in code
                    or "user_can_perform_destructive_action" in code
                    or "is_superuser" in code
                    or "is_staff" in code
                    or "PermissionDenied" in code,
                    "destructive action indicator",
                    required=False,
                )

    def check_routes(self):
        required = [
            "websites:index",
            "databases:index",
            "sslmanager:index",
            "backups:index",
            "tasklog:index",
            "serverfiles:browser",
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

    def check_security(self):
        self.expect("DEBUG disabled", not settings.DEBUG, str(settings.DEBUG), required=True)
        self.expect("Session cookie secure", getattr(settings, "SESSION_COOKIE_SECURE", False), required=True)
        self.expect("CSRF cookie secure", getattr(settings, "CSRF_COOKIE_SECURE", False), required=True)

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
