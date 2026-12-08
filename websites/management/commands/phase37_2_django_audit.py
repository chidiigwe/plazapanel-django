from django.core.management.base import BaseCommand
from websites.models import Website

class Command(BaseCommand):
    help = "Audit Django/Python app records prepared for PlazaPanel Phase 37.2."

    def add_arguments(self, parser):
        parser.add_argument("--verbose", action="store_true")

    def handle(self, *args, **options):
        websites = Website.objects.all().order_by("domain")
        django_sites = [w for w in websites if getattr(w, "is_django_app", False)]

        self.stdout.write(self.style.SUCCESS("PlazaPanel Phase 37.2 Django/Python app audit"))
        self.stdout.write("-" * 72)
        self.stdout.write(f"Total website records: {websites.count()}")
        self.stdout.write(f"Django/Python records: {len(django_sites)}")

        if not django_sites:
            self.stdout.write("")
            self.stdout.write("No Django/Python app records yet. This is expected until you create or edit a website with runtime/site type set to Python/Django.")
            return

        self.stdout.write("")
        self.stdout.write("Django/Python Sites")
        self.stdout.write("-" * 72)

        for site in django_sites:
            missing = []
            for field in [
                "django_project_module",
                "django_settings_module",
                "django_wsgi_module",
                "source_path",
                "venv_path",
                "requirements_path",
                "env_file_path",
                "gunicorn_service_name",
            ]:
                if not getattr(site, field, ""):
                    missing.append(field)

            status = "OK" if not missing else "INCOMPLETE"
            style = self.style.SUCCESS if status == "OK" else self.style.WARNING
            self.stdout.write(style(f"[{status}] {site.domain}"))
            self.stdout.write(f"  Runtime: {getattr(site, 'django_runtime_summary', '')}")
            self.stdout.write(f"  Source path: {getattr(site, 'source_path', '') or 'not set'}")
            self.stdout.write(f"  Virtualenv: {getattr(site, 'venv_path', '') or 'not set'}")
            self.stdout.write(f"  WSGI: {getattr(site, 'django_wsgi_module', '') or 'not set'}")
            self.stdout.write(f"  Gunicorn: {getattr(site, 'django_service_summary', '')}")
            self.stdout.write(f"  PostgreSQL DB: {getattr(site, 'postgresql_database_name', '') or 'not set'}")
            if missing:
                self.stdout.write(f"  Missing: {', '.join(missing)}")
