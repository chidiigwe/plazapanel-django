from pathlib import Path
import os
import shutil
import subprocess

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.urls import reverse, NoReverseMatch

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit PlazaPanel Phase 46 SSL manager completion assets and readiness without issuing or modifying certificates."

    def add_arguments(self, parser):
        parser.add_argument("--strict", action="store_true", help="Return a non-zero exit code if failures are found.")
        parser.add_argument("--no-service-check", action="store_true", help="Skip systemctl service checks.")

    def handle(self, *args, **options):
        self.strict = options["strict"]
        self.no_service_check = options["no_service_check"]
        self.checks = 0
        self.warnings = []
        self.failures = []
        self.project_root = Path.cwd()

        self.stdout.write("\nPlazaPanel Phase 46 SSL Manager Completion Audit")
        self.stdout.write("-" * 72)

        self.expect("Version metadata present", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_assets()
        self.check_settings()
        self.check_urls()
        self.check_model()
        self.check_code_and_templates()
        self.check_binaries()
        if not self.no_service_check:
            self.check_services()

        self.stdout.write("\nSafety reminder")
        self.stdout.write(
            "Phase 46 audit does not issue, renew, revoke, or modify live certificates. "
            "Use it to confirm SSL manager readiness before testing on a non-critical domain."
        )

        self.stdout.write("\nSummary")
        self.stdout.write(f"Checks completed: {self.checks}")
        self.stdout.write(f"Warnings: {len(self.warnings)}")
        self.stdout.write(f"Failures: {len(self.failures)}")
        for warning in self.warnings:
            self.stdout.write(self.style.WARNING(f"WARN: {warning}"))
        for failure in self.failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {failure}"))

        if self.failures and self.strict:
            raise CommandError("Phase 46 SSL manager audit failed.")
        self.stdout.write(self.style.SUCCESS("Phase 46 SSL manager audit completed."))

    def expect(self, label, condition, detail="", required=True):
        self.checks += 1
        if condition:
            self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {detail}" if detail else "")))
        elif required:
            message = f"{label}: {detail}"
            self.failures.append(message)
            self.stdout.write(self.style.ERROR(f"FAIL: {message}"))
        else:
            message = f"{label}: {detail}"
            self.warnings.append(message)
            self.stdout.write(self.style.WARNING(f"WARN: {message}"))

    def check_assets(self):
        required = [
            "docs/PHASE46_SSL_MANAGER_COMPLETION.md",
            "PHASE46_NOTES.md",
            "scripts/phase46_ssl_readiness.sh",
            "scripts/phase46_ssl_snapshot.sh",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 46 asset {rel}", path.exists(), str(path), required=True)

        for rel in ["scripts/phase46_ssl_readiness.sh", "scripts/phase46_ssl_snapshot.sh"]:
            path = self.project_root / rel
            self.expect(f"Phase 46 script executable {rel}", path.exists() and os.access(path, os.X_OK), str(path), required=True)

    def check_settings(self):
        enabled = getattr(settings, "PLAZAPANEL_SSL_PROVISIONING_ENABLED", None)
        self.expect("PLAZAPANEL_SSL_PROVISIONING_ENABLED configured", enabled is not None, enabled, required=True)

        web_root = getattr(settings, "PLAZAPANEL_WEB_ROOT", None)
        self.expect("PLAZAPANEL_WEB_ROOT configured", bool(web_root), web_root, required=True)

        backup_root = getattr(settings, "PLAZAPANEL_BACKUP_ROOT", None)
        self.expect("PLAZAPANEL_BACKUP_ROOT configured", bool(backup_root), backup_root, required=False)

    def check_urls(self):
        for name in ["sslmanager:index", "sslmanager:create"]:
            try:
                reverse(name)
                self.expect(f"URL {name} resolves", True, name, required=True)
            except NoReverseMatch as exc:
                self.expect(f"URL {name} resolves", False, str(exc), required=True)

        # Detail/action names vary across earlier phases; check for tokens in urls.py instead.
        urls_py = self.project_root / "sslmanager/urls.py"
        text = urls_py.read_text(errors="ignore") if urls_py.exists() else ""
        for token in ["detail", "delete", "issue", "renew", "https"]:
            self.expect(f"SSL URL token present {token}", token in text.lower(), token, required=False)

    def check_model(self):
        try:
            from sslmanager.models import SSLCertificate
            self.expect("SSL certificate model import", True, "sslmanager.models.SSLCertificate", required=True)
        except Exception as exc:
            self.expect("SSL certificate model import", False, str(exc), required=True)
            return

        fields = {f.name for f in SSLCertificate._meta.get_fields()}
        expected_fields = [
            "domain",
            "website",
            "status",
            "certificate_path",
            "private_key_path",
            "issuer",
            "expires_at",
            "created_by",
            "created_at",
            "updated_at",
        ]
        for field in expected_fields:
            self.expect(f"SSL field {field}", field in fields, field, required=False if field in {"issuer", "expires_at"} else True)

        try:
            count = SSLCertificate.objects.count()
            self.expect("SSL certificate records", True, count, required=True)
            for cert in SSLCertificate.objects.all()[:20]:
                domain = getattr(cert, "domain", "") or getattr(getattr(cert, "website", None), "domain", "")
                status = getattr(cert, "status", "")
                self.expect(f"SSL domain present #{cert.pk}", bool(domain), domain, required=False)
                self.expect(f"SSL status present #{cert.pk}", bool(status), status, required=False)
                for attr in ["certificate_path", "private_key_path"]:
                    value = getattr(cert, attr, "")
                    if value:
                        path = Path(value)
                        safe = path.is_absolute() and (
                            str(path).startswith("/etc/letsencrypt/")
                            or str(path).startswith("/etc/ssl/")
                            or str(path).startswith("/var/lib/letsencrypt/")
                        )
                        self.expect(f"SSL path safety {attr} #{cert.pk}", safe, value, required=False)
        except Exception as exc:
            self.expect("SSL certificate records readable", False, str(exc), required=False)

    def check_code_and_templates(self):
        required_files = [
            "sslmanager/models.py",
            "sslmanager/views.py",
            "sslmanager/forms.py",
            "sslmanager/urls.py",
            "sslmanager/admin.py",
        ]
        for rel in required_files:
            path = self.project_root / rel
            self.expect(f"SSL code file {rel}", path.exists(), str(path), required=True)

        optional_files = [
            "sslmanager/provisioning.py",
            "sslmanager/services.py",
            "sslmanager/tasks.py",
        ]
        for rel in optional_files:
            path = self.project_root / rel
            self.expect(f"SSL support file {rel}", path.exists(), str(path), required=False)

        template_dir = self.project_root / "templates/sslmanager"
        self.expect("SSL templates directory", template_dir.exists() and template_dir.is_dir(), str(template_dir), required=True)
        if template_dir.exists():
            templates = list(template_dir.glob("*.html"))
            self.expect("SSL templates present", bool(templates), f"{len(templates)} templates", required=True)

        combined = ""
        for rel in ["sslmanager/views.py", "sslmanager/provisioning.py", "sslmanager/services.py", "sslmanager/urls.py"]:
            path = self.project_root / rel
            if path.exists():
                combined += "\n" + path.read_text(errors="ignore")

        checks = [
            ("certbot", "certbot"),
            ("letsencrypt", "letsencrypt"),
            ("nginx", "nginx"),
            ("renew", "renew"),
            ("issue", "issue"),
            ("force https", "https"),
            ("task log", "TaskLog"),
        ]
        for label, token in checks:
            self.expect(f"SSL code references {label}", token.lower() in combined.lower(), token, required=False)

    def check_binaries(self):
        certbot = shutil.which("certbot")
        self.expect("certbot binary available", bool(certbot), certbot or "not found", required=False)

        openssl = shutil.which("openssl")
        self.expect("openssl binary available", bool(openssl), openssl or "not found", required=True)

        nginx = shutil.which("nginx")
        self.expect("nginx binary available", bool(nginx), nginx or "not found", required=True)

        if certbot:
            try:
                result = subprocess.run([certbot, "--version"], capture_output=True, text=True, timeout=10)
                output = (result.stdout or result.stderr).strip().splitlines()[0] if (result.stdout or result.stderr).strip() else "no output"
                self.expect("certbot --version", result.returncode == 0, output, required=False)
            except Exception as exc:
                self.expect("certbot --version", False, str(exc), required=False)

        if nginx:
            try:
                result = subprocess.run([nginx, "-t"], capture_output=True, text=True, timeout=15)
                output = (result.stdout + result.stderr).strip().splitlines()[-1] if (result.stdout + result.stderr).strip() else "no output"
                self.expect("nginx config test", result.returncode == 0, output, required=True)
            except Exception as exc:
                self.expect("nginx config test", False, str(exc), required=True)

    def check_services(self):
        for service in ["nginx", "plazapanel"]:
            try:
                result = subprocess.run(["systemctl", "is-active", service], capture_output=True, text=True, timeout=10)
                self.expect(f"Service {service} active", result.stdout.strip() == "active", result.stdout.strip(), required=True)
            except Exception as exc:
                self.expect(f"Service {service} active", False, str(exc), required=True)
