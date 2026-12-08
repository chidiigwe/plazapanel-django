from pathlib import Path
import os

from django.conf import settings
from django.core.management.base import BaseCommand

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_BUILD, PLAZAPANEL_STAGE


class Command(BaseCommand):
    help = "Audit Phase 42 update and rollback workflow assets."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit with failure if warnings/failures are found.")

    def handle(self, *args, **options):
        self.strict = options.get("strict")
        self.checks = 0
        self.warnings = []
        self.failures = []
        self.project_root = Path(settings.BASE_DIR).resolve()

        self.stdout.write("\nPlazaPanel Phase 42 Update + Rollback Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        required = [
            "updater/update_plazapanel.sh",
            "updater/README.md",
            "updater/update.env.example",
            "docs/PHASE42_UPDATE_ROLLBACK.md",
            "PHASE42_NOTES.md",
            "scripts/phase42_update_readiness.sh",
            "scripts/phase42_make_release_archive.sh",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Update asset {rel}", path.exists(), str(path), required=True)

        update_script = self.project_root / "updater/update_plazapanel.sh"
        if update_script.exists():
            self.expect("Update script executable", os.access(update_script, os.X_OK), str(update_script), required=True)
            text = update_script.read_text(errors="ignore")
            for token in [
                "--release-archive",
                "--dry-run",
                "rollback",
                "backup_current_app",
                "migrate --noinput",
                "collectstatic --noinput",
                "systemctl restart",
                "health_check",
            ]:
                self.expect(f"Update script contains {token}", token in text, token, required=True)

        expected_dirs = [
            "/opt/plazapanel/releases",
            "/opt/plazapanel/backups",
            "/opt/plazapanel/logs",
            "/opt/plazapanel/config",
        ]
        for d in expected_dirs:
            path = Path(d)
            self.expect(f"Product directory exists {d}", path.exists() and path.is_dir(), d, required=True)

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")
        for item in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {item}"))
        for item in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {item}"))

        if self.strict and (self.warnings or self.failures):
            raise SystemExit(1)

        self.stdout.write(self.style.SUCCESS("Phase 42 update/rollback audit completed."))

    def expect(self, label, condition, value="", required=False):
        self.checks += 1
        if condition:
            self.stdout.write(self.style.SUCCESS(f"OK: {label} - {value}"))
            return
        msg = f"{label}: {value}"
        if required:
            self.failures.append(msg)
            self.stdout.write(self.style.ERROR(f"FAIL: {msg}"))
        else:
            self.warnings.append(msg)
            self.stdout.write(self.style.WARNING(f"WARN: {msg}"))
