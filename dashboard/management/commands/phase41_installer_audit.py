from pathlib import Path
import os
import stat

from django.core.management.base import BaseCommand

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit PlazaPanel Phase 41 fresh VPS installer assets."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Exit non-zero if warnings or failures are found.")

    def handle(self, *args, **options):
        strict = options["strict"]
        checks = 0
        warnings = []
        failures = []

        def ok(label, detail=""):
            nonlocal checks
            checks += 1
            self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {detail}" if detail else "")))

        def warn(label, detail=""):
            nonlocal checks
            checks += 1
            msg = f"{label}" + (f": {detail}" if detail else "")
            warnings.append(msg)
            self.stdout.write(self.style.WARNING(f"WARN: {msg}"))

        def fail(label, detail=""):
            nonlocal checks
            checks += 1
            msg = f"{label}" + (f": {detail}" if detail else "")
            failures.append(msg)
            self.stdout.write(self.style.ERROR(f"FAIL: {msg}"))

        self.stdout.write("\nPlazaPanel Phase 41 Fresh VPS Installer Audit")
        self.stdout.write("-" * 72)

        if PLAZAPANEL_VERSION:
            ok("Version metadata present", PLAZAPANEL_VERSION)
        else:
            fail("Version metadata present", PLAZAPANEL_VERSION)

        if PLAZAPANEL_PHASE:
            ok("Phase metadata present", PLAZAPANEL_PHASE)
        else:
            fail("Phase metadata present", PLAZAPANEL_PHASE)

        if PLAZAPANEL_BUILD:
            ok("Build metadata present", PLAZAPANEL_BUILD)
        else:
            fail("Build metadata present", PLAZAPANEL_BUILD)

        project_root = Path.cwd()
        installer_root = project_root / "installer"
        required_files = [
            installer_root / "install_plazapanel.sh",
            installer_root / "plazapanel.env.example",
            installer_root / "README.md",
            installer_root / "systemd" / "plazapanel.service.template",
            installer_root / "nginx" / "plazapanel.conf.template",
            project_root / "docs" / "PHASE41_FRESH_VPS_INSTALLER.md",
            project_root / "PHASE41_NOTES.md",
            project_root / "scripts" / "phase41_installer_readiness.sh",
        ]
        for path in required_files:
            if path.exists():
                ok(f"Installer asset {path.relative_to(project_root)}", str(path))
            else:
                fail(f"Missing installer asset {path.relative_to(project_root)}")

        installer = installer_root / "install_plazapanel.sh"
        if installer.exists():
            mode = installer.stat().st_mode
            if mode & stat.S_IXUSR:
                ok("Installer executable", str(installer))
            else:
                warn("Installer is not executable", "chmod +x installer/install_plazapanel.sh")
            text = installer.read_text(errors="ignore")
            for token in ["--domain", "--admin-email", "systemctl", "nginx -t", "migrate --noinput", "collectstatic --noinput"]:
                if token in text:
                    ok(f"Installer contains {token}")
                else:
                    fail(f"Installer missing {token}")

        for directory in ["/opt/plazapanel/app", "/opt/plazapanel/releases", "/opt/plazapanel/backups", "/opt/plazapanel/installer", "/opt/plazapanel/logs", "/opt/plazapanel/config"]:
            path = Path(directory)
            if path.exists():
                ok(f"Product directory exists {directory}")
            else:
                warn(f"Product directory missing {directory}", "Phase 40 should create this directory on live systems")

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {checks}")
        self.stdout.write(f"Warnings: {len(warnings)}")
        self.stdout.write(f"Failures: {len(failures)}")
        for item in warnings:
            self.stdout.write(self.style.WARNING(f"- {item}"))
        for item in failures:
            self.stdout.write(self.style.ERROR(f"- {item}"))

        if failures or (strict and warnings):
            raise SystemExit(1)
        self.stdout.write(self.style.SUCCESS("Phase 41 installer audit completed."))
