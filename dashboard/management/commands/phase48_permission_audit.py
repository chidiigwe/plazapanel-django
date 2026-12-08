import os
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import NoReverseMatch, reverse

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit Phase 48 user/client permission model readiness without changing live permissions."

    def add_arguments(self, parser):
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Return an error code if required checks fail.",
        )

    def __init__(self):
        super().__init__()
        self.project_root = Path.cwd()
        self.checks = 0
        self.warnings = []
        self.failures = []

    def ok(self, label, detail=""):
        self.checks += 1
        msg = f"OK: {label}"
        if detail not in ("", None):
            msg += f" - {detail}"
        self.stdout.write(self.style.SUCCESS(msg))

    def warn(self, label, detail=""):
        self.checks += 1
        msg = f"{label}: {detail}" if detail not in ("", None) else label
        self.warnings.append(msg)
        self.stdout.write(self.style.WARNING(f"WARN: {msg}"))

    def fail(self, label, detail=""):
        self.checks += 1
        msg = f"{label}: {detail}" if detail not in ("", None) else label
        self.failures.append(msg)
        self.stdout.write(self.style.ERROR(f"FAIL: {msg}"))

    def expect(self, label, condition, detail="", required=True):
        if condition:
            self.ok(label, detail)
        elif required:
            self.fail(label, detail)
        else:
            self.warn(label, detail)

    def handle(self, *args, **options):
        strict = options["strict"]
        self.stdout.write("\nPlazaPanel Phase 48 User and Client Permission Model Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage", "Permission" in str(PLAZAPANEL_STAGE) or "Client" in str(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_auth_model()
        self.check_urls()
        self.check_resource_ownership()
        self.check_views_for_access_patterns()
        self.check_tasklog_visibility()
        self.check_clientportal_readiness()
        self.check_admin_safety()

        self.stdout.write("\nSafety reminder")
        self.stdout.write(
            "Phase 48 installs permission-model audit/readiness tooling only. "
            "It does not change live roles, groups, querysets, ownership, or destructive-action permissions."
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
            raise CommandError("Phase 48 permission model audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 48 user/client permission audit completed."))

    def check_assets(self):
        required = [
            "docs/PHASE48_USER_CLIENT_PERMISSION_MODEL.md",
            "PHASE48_NOTES.md",
            "scripts/phase48_permission_readiness.sh",
            "scripts/phase48_permission_snapshot.sh",
            "permissions/ROLE_MATRIX.md",
            "permissions/OBJECT_PERMISSION_CHECKLIST.md",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 48 asset {rel}", path.exists(), str(path), required=True)

        for rel in ["scripts/phase48_permission_readiness.sh", "scripts/phase48_permission_snapshot.sh"]:
            path = self.project_root / rel
            if path.exists():
                self.expect(f"Phase 48 script executable {rel}", os.access(path, os.X_OK), str(path), required=True)

    def check_auth_model(self):
        try:
            from django.contrib.auth import get_user_model
            from django.contrib.auth.models import Group, Permission
            User = get_user_model()
            self.ok("Auth user model import", f"{User.__module__}.{User.__name__}")
            self.ok("Group model import", "django.contrib.auth.models.Group")
            self.ok("Permission model import", "django.contrib.auth.models.Permission")

            user_fields = {f.name for f in User._meta.get_fields()}
            for field in ["is_staff", "is_superuser", "is_active", "groups", "user_permissions"]:
                self.expect(f"User field {field}", field in user_fields, field, required=True)

            self.ok("Existing users", User.objects.count())
            self.ok("Existing groups", Group.objects.count())

            recommended_groups = ["PlazaPanel Admin", "PlazaPanel Staff", "PlazaPanel Client"]
            existing = set(Group.objects.filter(name__in=recommended_groups).values_list("name", flat=True))
            for group in recommended_groups:
                self.expect(
                    f"Recommended group exists {group}",
                    group in existing,
                    "create before enabling client access",
                    required=False,
                )
        except Exception as exc:
            self.fail("Auth model inspection", str(exc))

    def check_urls(self):
        named_urls = [
            "websites:index",
            "databases:index",
            "sslmanager:index",
            "backups:index",
            "tasklog:index",
            "serverfiles:browser",
        ]
        for name in named_urls:
            try:
                reverse(name)
                self.ok(f"URL {name} resolves", name)
            except NoReverseMatch as exc:
                self.fail(f"URL {name} resolves", str(exc))

        for name in ["clientportal:index", "clientportal:dashboard", "accounts:login", "accounts:dashboard"]:
            try:
                reverse(name)
                self.ok(f"Optional/client URL {name} resolves", name)
            except Exception as exc:
                self.warn(f"Optional/client URL not yet available {name}", str(exc))

    def check_resource_ownership(self):
        checks = [
            ("websites.models", "Website", ["created_by", "domain", "document_root"]),
            ("databases.models", "DatabaseAccount", ["created_by", "website", "database_name", "database_user"]),
            ("sslmanager.models", "SSLCertificate", ["created_by", "website", "domain", "status"]),
            ("backups.models", "BackupJob", ["created_by", "website", "backup_type", "status"]),
        ]
        for module_name, model_name, fields in checks:
            try:
                module = __import__(module_name, fromlist=[model_name])
                Model = getattr(module, model_name)
                self.ok(f"Model import {module_name}.{model_name}")
                model_fields = {f.name for f in Model._meta.get_fields()}
                for field in fields:
                    self.expect(f"{model_name} field {field}", field in model_fields, field, required=True)
                self.ok(f"{model_name} records", Model.objects.count())
                if "created_by" in model_fields:
                    missing = Model.objects.filter(created_by__isnull=True).count()
                    self.expect(
                        f"{model_name} ownership mostly populated",
                        missing == 0,
                        f"records without created_by={missing}",
                        required=False,
                    )
            except Exception as exc:
                self.fail(f"Resource ownership inspection {module_name}.{model_name}", str(exc))

    def check_views_for_access_patterns(self):
        files = [
            "websites/views.py",
            "databases/views.py",
            "sslmanager/views.py",
            "backups/views.py",
            "tasklog/views.py",
            "serverfiles/views.py",
        ]
        joined = ""
        for rel in files:
            path = self.project_root / rel
            self.expect(f"View file {rel}", path.exists(), str(path), required=True)
            if path.exists():
                text = path.read_text(errors="ignore")
                joined += "\n" + text

                self.expect(
                    f"{rel} has login protection indicators",
                    ("LoginRequiredMixin" in text) or ("@login_required" in text) or ("login_required" in text),
                    "login protection check",
                    required=False,
                )
                self.expect(
                    f"{rel} has ownership/admin filtering indicators",
                    ("created_by" in text) or ("request.user" in text) or ("is_superuser" in text) or ("is_staff" in text),
                    "ownership or staff filtering check",
                    required=False,
                )

        for token in ["is_superuser", "is_staff", "request.user", "created_by", "get_queryset"]:
            self.expect(f"Permission code reference {token}", token in joined, token, required=False)

    def check_tasklog_visibility(self):
        try:
            from tasklog.models import TaskLog
            self.ok("TaskLog model import", "tasklog.models.TaskLog")
            fields = {f.name for f in TaskLog._meta.get_fields()}
            for field in ["created_at", "status", "action"]:
                self.expect(f"TaskLog field {field}", field in fields, field, required=False)
            for field in ["created_by", "user", "owner"]:
                if field in fields:
                    self.ok("TaskLog ownership field present", field)
                    break
            else:
                self.warn("TaskLog ownership field not found", "consider created_by/user for client-visible logs")
            self.ok("TaskLog records", TaskLog.objects.count())
        except Exception as exc:
            self.warn("TaskLog inspection skipped", str(exc))

    def check_clientportal_readiness(self):
        optional_paths = [
            "clientportal",
            "templates/clientportal",
            "accounts",
            "templates/accounts",
        ]
        for rel in optional_paths:
            path = self.project_root / rel
            self.expect(f"Optional client/account path {rel}", path.exists(), str(path), required=False)

        settings_text = ""
        for candidate in ["core/settings.py", "core/settings/production.py", "core/settings/base.py"]:
            path = self.project_root / candidate
            if path.exists():
                settings_text += "\n" + path.read_text(errors="ignore")
        for app_name in ["clientportal", "accounts", "django.contrib.auth"]:
            self.expect(f"Settings reference {app_name}", app_name in settings_text, app_name, required=False)

    def check_admin_safety(self):
        admin_files = [
            "websites/admin.py",
            "databases/admin.py",
            "sslmanager/admin.py",
            "backups/admin.py",
            "tasklog/admin.py",
        ]
        for rel in admin_files:
            path = self.project_root / rel
            self.expect(f"Admin file {rel}", path.exists(), str(path), required=False)

        self.expect("DEBUG disabled", not getattr(settings, "DEBUG", True), getattr(settings, "DEBUG", None), required=True)
        self.expect("Session cookie secure", getattr(settings, "SESSION_COOKIE_SECURE", False), getattr(settings, "SESSION_COOKIE_SECURE", None), required=True)
        self.expect("CSRF cookie secure", getattr(settings, "CSRF_COOKIE_SECURE", False), getattr(settings, "CSRF_COOKIE_SECURE", None), required=True)
