from __future__ import annotations

import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

try:
    from core.version import (
        PLAZAPANEL_VERSION,
        PLAZAPANEL_PHASE,
        PLAZAPANEL_BUILD,
        PLAZAPANEL_STAGE,
    )
except Exception:  # pragma: no cover
    PLAZAPANEL_VERSION = "unknown"
    PLAZAPANEL_PHASE = "unknown"
    PLAZAPANEL_BUILD = "unknown"
    PLAZAPANEL_STAGE = "unknown"


class Command(BaseCommand):
    help = "Audit Phase 40 product-structure readiness without moving the live PlazaPanel app."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit non-zero if any required check fails.")

    def handle(self, *args, **options):
        strict = options.get("strict")
        self.failures: list[str] = []
        self.warnings: list[str] = []
        self.checks = 0

        self.stdout.write("\nPlazaPanel Phase 40 Product Structure Audit")
        self.stdout.write("-" * 72)

        self.ok("Version", PLAZAPANEL_VERSION)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.ok("Build", PLAZAPANEL_BUILD)

        project_root = Path(settings.BASE_DIR).resolve()
        self.ok("Current live project root", str(project_root))
        self.expect("Current app still in existing live folder", project_root.name == "plazapanel_phase1", str(project_root), required=False)

        planned_root = Path("/opt/plazapanel")
        planned_dirs = {
            "app": planned_root / "app",
            "releases": planned_root / "releases",
            "backups": planned_root / "backups",
            "installer": planned_root / "installer",
            "logs": planned_root / "logs",
            "config": planned_root / "config",
        }
        self.ok("Planned product root", str(planned_root))
        for label, path in planned_dirs.items():
            self.expect(f"Planned directory {label}", path.exists() and path.is_dir(), str(path), required=True)

        release_docs = [
            project_root / "docs" / "PHASE40_PRODUCT_STRUCTURE.md",
            project_root / "docs" / "PLAZAPANEL_RELEASE_STRUCTURE.md",
            project_root / "PHASE40_NOTES.md",
        ]
        for doc in release_docs:
            self.expect(f"Documentation {doc.name}", doc.exists(), str(doc), required=True)

        scripts = [
            project_root / "scripts" / "phase40_release_readiness.sh",
            project_root / "scripts" / "phase40_structure_snapshot.sh",
        ]
        for script in scripts:
            self.expect(f"Script {script.name}", script.exists(), str(script), required=True)

        self._service_audit(project_root)
        self._settings_audit()

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")
        for item in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {item}"))
        for item in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {item}"))

        if strict and self.failures:
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("Phase 40 product-structure audit completed."))

    def _settings_audit(self):
        self.expect("DEBUG disabled", getattr(settings, "DEBUG", None) is False, getattr(settings, "DEBUG", None), required=True)
        self.expect("Provisioning flag present", hasattr(settings, "PLAZAPANEL_PROVISIONING_ENABLED"), getattr(settings, "PLAZAPANEL_PROVISIONING_ENABLED", None), required=True)
        self.expect("Backup root configured", bool(getattr(settings, "PLAZAPANEL_BACKUP_ROOT", "")), getattr(settings, "PLAZAPANEL_BACKUP_ROOT", None), required=True)
        self.expect("Web root configured", bool(getattr(settings, "PLAZAPANEL_WEB_ROOT", "")), getattr(settings, "PLAZAPANEL_WEB_ROOT", None), required=True)

    def _service_audit(self, project_root: Path):
        service_file = Path("/etc/systemd/system/plazapanel.service")
        self.expect("systemd service file", service_file.exists(), str(service_file), required=True)
        if not service_file.exists():
            return
        text = service_file.read_text(errors="ignore")
        self.expect("systemd WorkingDirectory is current live app", f"WorkingDirectory={project_root}" in text, "service still points to current app", required=True)
        self.expect("systemd ExecStart uses current venv", f"{project_root}/env/bin/gunicorn" in text, "gunicorn path", required=True)
        try:
            result = subprocess.run(["systemctl", "is-active", "plazapanel"], capture_output=True, text=True, timeout=10)
            self.expect("Service plazapanel active", result.stdout.strip() == "active", result.stdout.strip() or result.stderr.strip(), required=True)
        except Exception as exc:
            self.fail("Service plazapanel active", str(exc))

    def ok(self, label: str, value: object):
        self.checks += 1
        self.stdout.write(self.style.SUCCESS(f"OK: {label} - {value}"))

    def warn(self, label: str, value: object):
        self.checks += 1
        msg = f"{label}: {value}"
        self.warnings.append(msg)
        self.stdout.write(self.style.WARNING(f"WARN: {msg}"))

    def fail(self, label: str, value: object):
        self.checks += 1
        msg = f"{label}: {value}"
        self.failures.append(msg)
        self.stdout.write(self.style.ERROR(f"FAIL: {msg}"))

    def expect(self, label: str, condition: bool, value: object, *, required: bool):
        if condition:
            self.ok(label, value)
        elif required:
            self.fail(label, value)
        else:
            self.warn(label, value)
