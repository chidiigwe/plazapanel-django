from pathlib import Path
import os
import shutil
import subprocess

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
    help = "Audit Phase 45 database manager completion readiness without creating/deleting live databases."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit non-zero if failures are found.")

    def handle(self, *args, **options):
        self.strict = options["strict"]
        self.checks = 0
        self.warnings = []
        self.failures = []
        self.project_root = Path.cwd()

        self.stdout.write("\nPlazaPanel Phase 45 Database Manager Completion Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_settings()
        self.check_urls()
        self.check_models()
        self.check_code_files()
        self.check_database_records()
        self.check_cli_tools()
        self.check_services()

        self.stdout.write("\nSafety reminder")
        self.stdout.write(
            "Phase 45 audit does not create, reset, drop, or restore any live database. "
            "Use it to confirm the database-management layer is ready before manual workflow tests."
        )

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")

        for item in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {item}"))
        for item in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {item}"))

        if self.strict and self.failures:
            raise CommandError("Phase 45 database manager audit failed.")

        self.stdout.write(self.style.SUCCESS("Phase 45 database manager audit completed."))

    def ok(self, label, value=""):
        self.checks += 1
        self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {value}" if value != "" else "")))

    def warn(self, label, value=""):
        self.checks += 1
        message = f"{label}: {value}" if value != "" else label
        self.warnings.append(message)
        self.stdout.write(self.style.WARNING(f"WARN: {message}"))

    def fail(self, label, value=""):
        self.checks += 1
        message = f"{label}: {value}" if value != "" else label
        self.failures.append(message)
        self.stdout.write(self.style.ERROR(f"FAIL: {message}"))

    def expect(self, label, condition, value="", required=True):
        if condition:
            self.ok(label, value)
        elif required:
            self.fail(label, value)
        else:
            self.warn(label, value)

    def check_assets(self):
        required = [
            "docs/PHASE45_DATABASE_MANAGER_COMPLETION.md",
            "PHASE45_NOTES.md",
            "scripts/phase45_database_readiness.sh",
            "scripts/phase45_database_snapshot.sh",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 45 asset {rel}", path.exists(), str(path), required=True)

        for rel in ["scripts/phase45_database_readiness.sh", "scripts/phase45_database_snapshot.sh"]:
            path = self.project_root / rel
            if path.exists():
                self.expect(f"Phase 45 script executable {rel}", os.access(path, os.X_OK), str(path), required=True)

    def check_settings(self):
        enabled = bool(getattr(settings, "PLAZAPANEL_DB_PROVISIONING_ENABLED", False))
        self.expect("PLAZAPANEL_DB_PROVISIONING_ENABLED configured", enabled, str(enabled), required=True)

        mariadb_host = getattr(settings, "PLAZAPANEL_MARIADB_HOST", "localhost")
        mariadb_port = str(getattr(settings, "PLAZAPANEL_MARIADB_PORT", "3306"))
        self.expect("MariaDB host configured", bool(mariadb_host), mariadb_host, required=True)
        self.expect("MariaDB port configured", bool(mariadb_port), mariadb_port, required=True)

    def check_urls(self):
        for name in [
            "databases:index",
            "databases:create",
        ]:
            try:
                reverse(name)
                self.ok(f"URL {name} resolves", name)
            except NoReverseMatch as exc:
                self.fail(f"URL {name} resolves", str(exc))

        # Detail/edit/delete/reset routes often require an object id. Confirm the URLconf exists through code inspection.
        urls_file = self.project_root / "databases/urls.py"
        if urls_file.exists():
            text = urls_file.read_text(errors="ignore")
            for token in ["detail", "delete", "reset", "password"]:
                if token in text:
                    self.ok(f"Database URL token present {token}", token)
                else:
                    self.warn(f"Database URL token not found {token}", "verify manually if route uses a different name")

    def check_models(self):
        try:
            from databases.models import DatabaseAccount
            self.ok("Database model import", "databases.models.DatabaseAccount")
        except Exception as exc:
            self.fail("Database model import", str(exc))
            return

        field_names = {field.name for field in DatabaseAccount._meta.get_fields()}
        expected_fields = [
            "database_name",
            "database_user",
            "database_host",
            "website",
            "created_by",
            "created_at",
            "updated_at",
        ]
        for field in expected_fields:
            self.expect(f"Database field {field}", field in field_names, field, required=(field in {"database_name", "database_user"}))

        methods = ["set_password", "get_password"]
        for method in methods:
            self.expect(f"Database password method {method}", hasattr(DatabaseAccount, method), method, required=True)

    def check_code_files(self):
        required = [
            "databases/models.py",
            "databases/views.py",
            "databases/forms.py",
            "databases/urls.py",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Database code file {rel}", path.exists(), str(path), required=True)

        optional = [
            "databases/provisioning.py",
            "databases/services.py",
            "databases/admin.py",
        ]
        for rel in optional:
            path = self.project_root / rel
            self.expect(f"Database support file {rel}", path.exists(), str(path), required=False)

        templates_dir = self.project_root / "templates/databases"
        self.expect("Database templates directory", templates_dir.exists(), str(templates_dir), required=True)
        if templates_dir.exists():
            templates = list(templates_dir.glob("*.html"))
            self.expect("Database templates present", len(templates) >= 1, f"{len(templates)} templates", required=True)

        # Inspect deployment/provisioning references without executing them.
        combined = ""
        for rel in ["databases/views.py", "databases/forms.py", "databases/models.py", "databases/provisioning.py", "databases/services.py"]:
            path = self.project_root / rel
            if path.exists():
                combined += "\n" + path.read_text(errors="ignore")
        for token in ["CREATE DATABASE", "DROP DATABASE", "mysql", "mariadb", "MYSQL_PWD", "password"]:
            if token.lower() in combined.lower():
                self.ok(f"Database code references {token}", token)
            else:
                self.warn(f"Database code reference not found {token}", "verify implementation path manually")

    def check_database_records(self):
        try:
            from databases.models import DatabaseAccount
        except Exception:
            return

        count = DatabaseAccount.objects.count()
        self.ok("Database records", str(count))

        seen = set()
        for db in DatabaseAccount.objects.all()[:20]:
            name = getattr(db, "database_name", "")
            user = getattr(db, "database_user", "")
            host = getattr(db, "database_host", "") or "localhost"
            self.expect(f"Database name present #{db.pk}", bool(name), name, required=True)
            self.expect(f"Database user present #{db.pk}", bool(user), user, required=True)
            self.expect(f"Database host present/default #{db.pk}", bool(host), host, required=True)

            if name in seen:
                self.warn(f"Duplicate database name in PlazaPanel records {name}", f"record #{db.pk}")
            seen.add(name)

            if " " in name or " " in user:
                self.fail(f"Database identifiers contain spaces #{db.pk}", f"{name} / {user}")

            if hasattr(db, "get_password"):
                try:
                    password = db.get_password()
                    if password:
                        self.ok(f"Database stored password retrievable #{db.pk}", "password present, value not printed")
                    else:
                        self.warn(f"Database stored password missing #{db.pk}", name)
                except Exception as exc:
                    self.warn(f"Database password retrieval failed #{db.pk}", str(exc))

    def check_cli_tools(self):
        for binary in ["mysql", "mysqldump"]:
            path = shutil.which(binary)
            self.expect(f"{binary} binary available", bool(path), path or "not found", required=True)

        # Do not print secrets. Just test client availability/version.
        for binary in ["mysql", "mysqldump"]:
            path = shutil.which(binary)
            if not path:
                continue
            try:
                result = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=10)
                self.expect(f"{binary} --version", result.returncode == 0, (result.stdout or result.stderr).strip(), required=True)
            except Exception as exc:
                self.warn(f"{binary} --version failed", str(exc))

    def check_services(self):
        for service in ["mariadb"]:
            try:
                result = subprocess.run(["systemctl", "is-active", service], capture_output=True, text=True, timeout=10)
                status = result.stdout.strip() or result.stderr.strip()
                self.expect(f"Service {service} active", status == "active", status, required=True)
            except Exception as exc:
                self.fail(f"Service {service} active", str(exc))

        # Useful but not hard fail; some systems name service mysql.
        try:
            result = subprocess.run(["systemctl", "is-active", "mysql"], capture_output=True, text=True, timeout=10)
            status = result.stdout.strip() or result.stderr.strip()
            if status == "active":
                self.ok("Service mysql active", status)
        except Exception:
            pass
