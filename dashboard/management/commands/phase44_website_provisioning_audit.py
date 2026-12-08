import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.urls import reverse, NoReverseMatch

from core.version import PLAZAPANEL_VERSION, PLAZAPANEL_PHASE, PLAZAPANEL_STAGE, PLAZAPANEL_BUILD


class Command(BaseCommand):
    help = "Audit Phase 44 website provisioning readiness without creating, modifying, or deleting websites."

    def add_arguments(self, parser):
        parser.add_argument('--strict', action='store_true', help='Exit non-zero if failures are found.')
        parser.add_argument('--skip-system-services', action='store_true', help='Skip systemctl/nginx command checks.')

    def handle(self, *args, **options):
        strict = options.get('strict')
        skip_services = options.get('skip_system_services')
        self.failures = []
        self.warnings = []
        self.checks = 0
        self.project_root = Path.cwd()

        self.stdout.write("\nPlazaPanel Phase 44 Website Provisioning Polish Audit")
        self.stdout.write("-" * 72)

        self.expect("Version", bool(PLAZAPANEL_VERSION), PLAZAPANEL_VERSION, required=True)
        self.expect("Phase metadata present", bool(PLAZAPANEL_PHASE), PLAZAPANEL_PHASE, required=True)
        self.expect("Stage metadata present", bool(PLAZAPANEL_STAGE), PLAZAPANEL_STAGE, required=True)
        self.expect("Build metadata present", bool(PLAZAPANEL_BUILD), PLAZAPANEL_BUILD, required=True)

        self.check_required_assets()
        self.check_settings()
        self.check_urls()
        self.check_models_and_records()
        self.check_templates_and_views()
        if not skip_services:
            self.check_system_commands()

        self.stdout.write("\nSafety reminder")
        self.stdout.write("Phase 44 audit does not create, suspend, delete, or rebuild any live website. Use it to confirm the provisioning layer is ready before manual workflow tests.")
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
        self.stdout.write(self.style.SUCCESS("Phase 44 website provisioning audit completed."))

    def expect(self, label, condition, detail='', *, required=False):
        self.checks += 1
        if condition:
            self.stdout.write(self.style.SUCCESS(f"OK: {label}" + (f" - {detail}" if detail not in (None, '') else '')))
        else:
            message = f"{label}" + (f": {detail}" if detail not in (None, '') else '')
            if required:
                self.failures.append(message)
                self.stdout.write(self.style.ERROR(f"FAIL: {message}"))
            else:
                self.warnings.append(message)
                self.stdout.write(self.style.WARNING(f"WARN: {message}"))

    def check_required_assets(self):
        required = [
            "docs/PHASE44_WEBSITE_PROVISIONING_POLISH.md",
            "PHASE44_NOTES.md",
            "scripts/phase44_website_readiness.sh",
            "scripts/phase44_vhost_snapshot.sh",
        ]
        for rel in required:
            path = self.project_root / rel
            self.expect(f"Phase 44 asset {rel}", path.exists(), str(path), required=True)

    def check_settings(self):
        web_root = getattr(settings, 'PLAZAPANEL_WEB_ROOT', None)
        self.expect("PLAZAPANEL_WEB_ROOT configured", bool(web_root), web_root, required=True)
        if web_root:
            root = Path(web_root)
            self.expect("PLAZAPANEL_WEB_ROOT exists", root.exists() and root.is_dir(), str(root), required=True)
            self.expect("PLAZAPANEL_WEB_ROOT absolute", root.is_absolute(), str(root), required=True)

        self.expect("Provisioning enabled flag present", hasattr(settings, 'PLAZAPANEL_PROVISIONING_ENABLED'), getattr(settings, 'PLAZAPANEL_PROVISIONING_ENABLED', None), required=True)
        self.expect("Website/app root safe current project", str(self.project_root).startswith('/opt/plazapanel'), str(self.project_root), required=True)

    def check_urls(self):
        names = [
            'websites:index',
            'websites:create',
        ]
        optional = [
            'websites:detail',
        ]
        for name in names:
            try:
                reverse(name)
            except NoReverseMatch as exc:
                self.expect(f"URL {name} resolves", False, str(exc), required=True)
            else:
                self.expect(f"URL {name} resolves", True, name, required=True)
        # Detail may need pk/slug, so only verify the namespace exists through root URL checks elsewhere.
        self.expect("Website detail URL check deferred", True, "requires object id/slug")

    def check_models_and_records(self):
        try:
            from websites.models import Website
        except Exception as exc:
            self.expect("Website model import", False, str(exc), required=True)
            return
        self.expect("Website model import", True, "websites.models.Website", required=True)

        fields = {f.name for f in Website._meta.get_fields()}
        important = [
            'domain', 'document_root', 'status', 'site_type', 'created_by', 'created_at', 'updated_at'
        ]
        for field in important:
            self.expect(f"Website field {field}", field in fields, field, required=(field in {'domain', 'document_root'}))

        count = Website.objects.count()
        self.expect("Website records", True, str(count), required=False)
        for site in Website.objects.all()[:20]:
            domain = getattr(site, 'domain', '')
            docroot = getattr(site, 'document_root', '')
            self.expect(f"Website domain present #{site.pk}", bool(domain), domain, required=True)
            if docroot:
                root = Path(docroot)
                self.expect(f"Website document root absolute {domain}", root.is_absolute(), docroot, required=True)
                web_root = Path(getattr(settings, 'PLAZAPANEL_WEB_ROOT', '/var/www/plazapanel')).resolve()
                try:
                    root.resolve().relative_to(web_root)
                    inside = True
                except Exception:
                    inside = False

                site_type = str(getattr(site, "site_type", "") or "").lower()
                app_source_path = str(root.resolve()).startswith("/home/") and "/apps/" in str(root.resolve())

                if inside:
                    self.expect(f"Website document root under PLAZAPANEL_WEB_ROOT {domain}", True, docroot, required=True)
                elif app_source_path:
                    self.expect(
                        f"Website app source path allowed {domain}",
                        True,
                        f"{docroot} ({site_type or 'site_type unset'})",
                        required=True,
                    )
                else:
                    self.expect(f"Website document root under PLAZAPANEL_WEB_ROOT {domain}", False, docroot, required=True)
            else:
                self.expect(f"Website document root configured {domain}", False, "empty", required=False)

    def check_templates_and_views(self):
        candidates = [
            'websites/views.py',
            'websites/urls.py',
            'websites/models.py',
            'websites/forms.py',
            'websites/deployment.py',
        ]
        for rel in candidates:
            path = self.project_root / rel
            self.expect(f"Website code file {rel}", path.exists(), str(path), required=(rel != 'websites/forms.py'))

        templates_dir = self.project_root / 'templates' / 'websites'
        self.expect("Website templates directory", templates_dir.exists() and templates_dir.is_dir(), str(templates_dir), required=True)
        if templates_dir.exists():
            template_count = len(list(templates_dir.glob('*.html')))
            self.expect("Website templates present", template_count > 0, f"{template_count} templates", required=True)

        deployment = self.project_root / 'websites' / 'deployment.py'
        if deployment.exists():
            text = deployment.read_text(errors='ignore')
            for token in ['nginx', 'systemctl', 'document_root']:
                self.expect(f"Deployment helper references {token}", token in text, token, required=False)

    def check_system_commands(self):
        nginx_available = Path('/usr/sbin/nginx').exists() or Path('/bin/nginx').exists() or Path('/usr/bin/nginx').exists()
        self.expect("nginx binary available", nginx_available, "nginx", required=True)
        if nginx_available:
            try:
                result = subprocess.run(['nginx', '-t'], capture_output=True, text=True, timeout=20)
                detail = (result.stderr or result.stdout or '').strip().splitlines()[-1] if (result.stderr or result.stdout) else f"returncode={result.returncode}"
                self.expect("nginx config test", result.returncode == 0, detail, required=True)
            except Exception as exc:
                self.expect("nginx config test", False, str(exc), required=True)

        for service in ['nginx', 'php8.3-fpm']:
            try:
                result = subprocess.run(['systemctl', 'is-active', service], capture_output=True, text=True, timeout=10)
                self.expect(f"Service {service} active", result.stdout.strip() == 'active', result.stdout.strip() or result.stderr.strip(), required=(service == 'nginx'))
            except Exception as exc:
                self.expect(f"Service {service} active", False, str(exc), required=False)
