from pathlib import Path
import os
import shutil
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse, NoReverseMatch

try:
    from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD
except Exception:  # pragma: no cover
    PLAZAPANEL_VERSION = PLAZAPANEL_PHASE = PLAZAPANEL_STAGE = PLAZAPANEL_BUILD = "unknown"


class Command(BaseCommand):
    help = "Audit Phase 47 backup scheduling readiness without enabling scheduled backups."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit non-zero if required checks fail.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.checks = 0
        self.warnings = []
        self.failures = []
        self.project_root = Path.cwd()

    def ok(self, label, detail=""):
        self.checks += 1
        self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {detail}" if detail else "")))

    def warn(self, label, detail=""):
        self.checks += 1
        msg = f"{label}" + (f": {detail}" if detail else "")
        self.warnings.append(msg)
        self.stdout.write(self.style.WARNING(f"WARN: {msg}"))

    def fail(self, label, detail=""):
        self.checks += 1
        msg = f"{label}" + (f": {detail}" if detail else "")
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
        self.stdout.write("\nPlazaPanel Phase 47 Backup Scheduling Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_settings_and_paths()
        self.check_urls_and_models()
        self.check_scheduling_tools()
        self.check_backup_records()
        self.check_services()

        self.stdout.write("\nSafety reminder")
        self.stdout.write("Phase 47 installs audit/readiness tooling only. It does not enable cron jobs, systemd timers, or automatic backup execution. Test schedules on a non-critical site first.")

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")
        for warning in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {warning}"))
        for failure in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {failure}"))
        if strict and self.failures:
            raise CommandError("Phase 47 backup scheduling audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 47 backup scheduling audit completed."))

    def check_assets(self):
        required = [
            "docs/PHASE47_BACKUP_SCHEDULING.md",
            "PHASE47_NOTES.md",
            "scripts/phase47_backup_schedule_readiness.sh",
            "scripts/phase47_backup_snapshot.sh",
            "backup_scheduling/systemd/plazapanel-backup-schedule.service.example",
            "backup_scheduling/systemd/plazapanel-backup-schedule.timer.example",
            "backup_scheduling/cron/plazapanel-backups.example",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 47 asset {rel}", path.exists(), str(path), required=True)
        for rel in ["scripts/phase47_backup_schedule_readiness.sh", "scripts/phase47_backup_snapshot.sh"]:
            path = self.project_root / rel
            if path.exists():
                self.expect(f"Phase 47 script executable {rel}", os.access(path, os.X_OK), str(path), required=True)

    def check_settings_and_paths(self):
        backup_root = Path(getattr(settings, "PLAZAPANEL_BACKUP_ROOT", "/var/backups/plazapanel"))
        web_root = Path(getattr(settings, "PLAZAPANEL_WEB_ROOT", "/var/www/plazapanel"))
        self.expect("PLAZAPANEL_BACKUP_ROOT configured", bool(str(backup_root)), str(backup_root), required=True)
        self.expect("PLAZAPANEL_BACKUP_ROOT absolute", backup_root.is_absolute(), str(backup_root), required=True)
        self.expect("PLAZAPANEL_BACKUP_ROOT exists", backup_root.exists(), str(backup_root), required=True)
        self.expect("PLAZAPANEL_WEB_ROOT configured", bool(str(web_root)), str(web_root), required=True)
        self.expect("Backup provisioning flag configured", hasattr(settings, "PLAZAPANEL_BACKUP_PROVISIONING_ENABLED"), str(getattr(settings, "PLAZAPANEL_BACKUP_PROVISIONING_ENABLED", None)), required=True)
        self.expect("Backup provisioning enabled", bool(getattr(settings, "PLAZAPANEL_BACKUP_PROVISIONING_ENABLED", False)), str(getattr(settings, "PLAZAPANEL_BACKUP_PROVISIONING_ENABLED", None)), required=True)

        for optional in ["PLAZAPANEL_BACKUP_SCHEDULING_ENABLED", "PLAZAPANEL_BACKUP_RETENTION_DAYS", "PLAZAPANEL_BACKUP_SCHEDULE_MODE"]:
            if hasattr(settings, optional):
                self.ok(f"Optional scheduling setting present {optional}", str(getattr(settings, optional)))
            else:
                self.warn(f"Optional scheduling setting not yet configured {optional}", "expected before enabling automatic schedules")

    def check_urls_and_models(self):
        for name in ["backups:index", "backups:create"]:
            try:
                reverse(name)
                self.ok(f"URL {name} resolves", name)
            except NoReverseMatch as exc:
                self.fail(f"URL {name} resolves", str(exc))

        for token in ["detail", "run", "download", "restore", "delete"]:
            try:
                import backups.urls as backup_urls
                joined = "\n".join(str(getattr(p, "name", "")) for p in getattr(backup_urls, "urlpatterns", []))
                self.expect(f"Backup URL token present {token}", token in joined, token, required=False)
            except Exception as exc:
                self.warn("Could not inspect backup URL tokens", str(exc))
                break

        try:
            from backups.models import BackupJob
            self.ok("Backup model import", "backups.models.BackupJob")
            fields = {f.name for f in BackupJob._meta.get_fields()}
            for field in ["website", "backup_type", "status", "file_path", "file_size", "created_by", "created_at", "updated_at"]:
                self.expect(f"Backup field {field}", field in fields, field, required=True)
            for possible in ["schedule", "retention_days", "is_scheduled", "last_run_at", "next_run_at"]:
                self.expect(f"Optional scheduling field {possible}", possible in fields, possible, required=False)
        except Exception as exc:
            self.fail("Backup model import", str(exc))

        for rel in ["backups/models.py", "backups/views.py", "backups/forms.py", "backups/urls.py", "backups/provisioning.py", "backups/admin.py"]:
            path = self.project_root / rel
            self.expect(f"Backup code file {rel}", path.exists(), str(path), required=True)

        templates_dir = self.project_root / "templates/backups"
        self.expect("Backup templates directory", templates_dir.exists(), str(templates_dir), required=True)
        if templates_dir.exists():
            count = len(list(templates_dir.glob("*.html")))
            self.expect("Backup templates present", count >= 3, f"{count} templates", required=True)

        code = ""
        for rel in ["backups/provisioning.py", "backups/views.py", "backups/models.py"]:
            path = self.project_root / rel
            if path.exists():
                code += "\n" + path.read_text(errors="ignore")
        for token in ["mysqldump", "tarfile", "restore", "TaskLog", "backup"]:
            self.expect(f"Backup code references {token}", token in code, token, required=False)

    def check_scheduling_tools(self):
        for binary in ["systemctl", "crontab", "find"]:
            found = shutil.which(binary)
            self.expect(f"Scheduling/helper binary available {binary}", bool(found), found or "not found", required=False)

        timer = Path("/etc/systemd/system/plazapanel-backup-schedule.timer")
        service = Path("/etc/systemd/system/plazapanel-backup-schedule.service")
        cron = Path("/etc/cron.d/plazapanel-backups")
        self.expect("Systemd backup timer not automatically enabled", not timer.exists(), str(timer), required=False)
        self.expect("Systemd backup service not automatically installed", not service.exists(), str(service), required=False)
        self.expect("Cron backup schedule not automatically installed", not cron.exists(), str(cron), required=False)

    def check_backup_records(self):
        try:
            from backups.models import BackupJob
            count = BackupJob.objects.count()
            self.ok("Backup records", str(count))
            fields = {f.name for f in BackupJob._meta.get_fields()}
            completed = BackupJob.objects.filter(status__iexact="completed").count() if "status" in fields else 0
            self.ok("Completed backup records", str(completed))
            missing_paths = 0
            for job in BackupJob.objects.all()[:20]:
                file_path = str(getattr(job, "file_path", "") or "")
                status = str(getattr(job, "status", "") or "")
                if status.lower() in {"completed", "success", "successful"} and not file_path:
                    missing_paths += 1
            self.expect("Completed backups have file paths in sampled records", missing_paths == 0, f"missing={missing_paths}", required=False)
        except Exception as exc:
            self.warn("Could not inspect backup records", str(exc))

    def check_services(self):
        for service in ["plazapanel", "nginx", "mariadb"]:
            try:
                result = subprocess.run(["systemctl", "is-active", service], text=True, capture_output=True, timeout=10)
                self.expect(f"Service {service} active", result.stdout.strip() == "active", result.stdout.strip() or result.stderr.strip(), required=(service == "plazapanel"))
            except Exception as exc:
                self.warn(f"Service {service} status unavailable", str(exc))
