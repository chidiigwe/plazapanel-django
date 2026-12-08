from django.core.management.base import BaseCommand
from websites.models import Website


def is_django_python_site(website):
    blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
        str(getattr(website, "django_settings_module", "")),
        str(getattr(website, "python_version", "")),
    ]).lower()

    return any(keyword in blob for keyword in ["python", "django", "flask", "fastapi", "wsgi", "asgi"])


def value(website, name, fallback=""):
    current = getattr(website, name, "") or ""
    return str(current).strip() or fallback


def plan_context(website):
    domain = value(website, "domain")
    system_user = value(website, "system_user", f"wp_{domain.replace('.', '')[:20]}")
    app_root = value(website, "app_root", f"/home/{system_user}/apps/{domain}")
    source_path = value(website, "source_path", f"{app_root}/source")
    venv_path = value(website, "venv_path", f"{app_root}/env")
    requirements_path = value(website, "requirements_path", f"{source_path}/requirements.txt")
    env_file_path = value(website, "env_file_path", f"{app_root}/.env")
    static_root = value(website, "static_root", f"{app_root}/staticfiles")
    media_root = value(website, "media_root", f"{app_root}/media")
    logs_root = f"{app_root}/logs"
    backups_root = f"{app_root}/backups"
    wsgi_module = value(website, "django_wsgi_module", "core.wsgi:application")
    settings_module = value(website, "django_settings_module", "core.settings")
    gunicorn_service = value(website, "gunicorn_service_name", domain)
    gunicorn_socket = value(website, "gunicorn_socket_path", f"/run/gunicorn/{domain}.sock")
    pg_host = value(website, "postgresql_database_host", "localhost")
    pg_db = value(website, "postgresql_database_name")
    pg_user = value(website, "postgresql_database_user")
    nginx_available = f"/etc/nginx/sites-available/plazapanel-{domain}.conf"
    nginx_enabled = f"/etc/nginx/sites-enabled/plazapanel-{domain}.conf"

    missing = []
    required = [
        ("Django project module", value(website, "django_project_module")),
        ("WSGI module", value(website, "django_wsgi_module")),
        ("Settings module", value(website, "django_settings_module")),
        ("Source path", source_path),
        ("Virtualenv path", venv_path),
        ("PostgreSQL database name", pg_db),
        ("PostgreSQL database user", pg_user),
        ("Gunicorn service", gunicorn_service),
        ("Gunicorn socket", gunicorn_socket),
    ]
    for label, current in required:
        if not current:
            missing.append(label)

    command_groups = [
        {
            "title": "Account and directories",
            "commands": [
                f"lxc exec django-pg01 -- id -u {system_user} || lxc exec django-pg01 -- adduser --disabled-password --gecos '' {system_user}",
                f"lxc exec django-pg01 -- mkdir -p {source_path}",
                f"lxc exec django-pg01 -- mkdir -p {static_root}",
                f"lxc exec django-pg01 -- mkdir -p {media_root}",
                f"lxc exec django-pg01 -- mkdir -p {logs_root}",
                f"lxc exec django-pg01 -- mkdir -p {backups_root}",
                f"lxc exec django-pg01 -- chown -R {system_user}:{system_user} {app_root}",
            ],
        },
        {
            "title": "Python virtual environment",
            "commands": [
                f"lxc exec django-pg01 -- python3 -m venv {venv_path}",
                f"lxc exec django-pg01 -- {venv_path}/bin/pip install --upgrade pip wheel setuptools",
                f"lxc exec django-pg01 -- {venv_path}/bin/pip install -r {requirements_path}",
            ],
        },
        {
            "title": "PostgreSQL",
            "commands": [
                f"lxc exec django-pg01 -- sudo -u postgres createuser {pg_user or '<postgres_user>'}",
                f"lxc exec django-pg01 -- sudo -u postgres createdb -O {pg_user or '<postgres_user>'} {pg_db or '<postgres_db>'}",
            ],
        },
        {
            "title": "Environment file",
            "commands": [
                f"write {env_file_path}",
                f"include DJANGO_SETTINGS_MODULE={settings_module}",
                f"include DATABASE_URL=postgres://{pg_user or '<postgres_user>'}:<password>@{pg_host}/{pg_db or '<postgres_db>'}",
            ],
        },
        {
            "title": "Gunicorn systemd service",
            "commands": [
                f"write /etc/systemd/system/{gunicorn_service}.service",
                f"ExecStart={venv_path}/bin/gunicorn {wsgi_module} --bind unix:{gunicorn_socket}",
                "lxc exec django-pg01 -- systemctl daemon-reload",
                f"lxc exec django-pg01 -- systemctl enable {gunicorn_service}",
            ],
        },
        {
            "title": "Nginx reverse proxy",
            "commands": [
                f"write {nginx_available}",
                f"serve static from {static_root}",
                f"serve media from {media_root}",
                f"proxy_pass http://unix:{gunicorn_socket}",
                f"ln -s {nginx_available} {nginx_enabled}",
                "lxc exec django-pg01 -- nginx -t",
            ],
        },
        {
            "title": "Django operations",
            "commands": [
                f"lxc exec django-pg01 -- {venv_path}/bin/python {source_path}/manage.py migrate",
                f"lxc exec django-pg01 -- {venv_path}/bin/python {source_path}/manage.py collectstatic --noinput",
            ],
        },
        {
            "title": "Restart and verify",
            "commands": [
                f"lxc exec django-pg01 -- systemctl restart {gunicorn_service}",
                f"lxc exec django-pg01 -- systemctl status {gunicorn_service} --no-pager",
                "lxc exec django-pg01 -- nginx -t",
            ],
        },
    ]

    generated_files = [
        (".env", env_file_path),
        ("Gunicorn service", f"/etc/systemd/system/{gunicorn_service}.service"),
        ("Nginx site config", nginx_available),
        ("Nginx enabled symlink", nginx_enabled),
    ]

    return {
        "domain": domain,
        "system_user": system_user,
        "target_container": "django-pg01",
        "app_root": app_root,
        "source_path": source_path,
        "venv_path": venv_path,
        "requirements_path": requirements_path,
        "env_file_path": env_file_path,
        "static_root": static_root,
        "media_root": media_root,
        "wsgi_module": wsgi_module,
        "settings_module": settings_module,
        "gunicorn_service": gunicorn_service,
        "gunicorn_socket": gunicorn_socket,
        "postgresql_host": pg_host,
        "postgresql_database": pg_db,
        "postgresql_user": pg_user,
        "nginx_available": nginx_available,
        "nginx_enabled": nginx_enabled,
        "missing": missing,
        "command_groups": command_groups,
        "generated_files": generated_files,
    }


class Command(BaseCommand):
    help = "Show read-only Django deployment plans for Django/Python website records."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="Show plans for all Django/Python website records.")
        parser.add_argument("--domain", type=str, help="Show a plan for one domain.")
        parser.add_argument("--include-non-django", action="store_true", help="Debug mode: include non-Django records instead of skipping them.")

    def handle(self, *args, **options):
        qs = Website.objects.all().order_by("domain")
        if options.get("domain"):
            qs = qs.filter(domain=options["domain"])

        self.stdout.write("PlazaPanel Phase 37.3A.1 Django deployment plan")
        self.stdout.write("-" * 72)

        shown = 0
        skipped = 0

        for website in qs:
            if not options.get("include_non_django") and not is_django_python_site(website):
                skipped += 1
                self.stdout.write(self.style.WARNING(f"Skipping non-Django/Python site: {website.domain}"))
                continue

            ctx = plan_context(website)
            shown += 1

            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS(f"Domain: {ctx['domain']}"))
            self.stdout.write(f"Target container: {ctx['target_container']}")
            self.stdout.write(f"System user: {ctx['system_user']}")
            self.stdout.write(f"App root: {ctx['app_root']}")
            self.stdout.write(f"Source path: {ctx['source_path']}")
            self.stdout.write(f"Virtualenv: {ctx['venv_path']}")
            self.stdout.write(f"WSGI: {ctx['wsgi_module']}")
            self.stdout.write(f"Settings: {ctx['settings_module']}")
            self.stdout.write(f"Gunicorn service: {ctx['gunicorn_service']}")
            self.stdout.write(f"Gunicorn socket: {ctx['gunicorn_socket']}")
            self.stdout.write(f"PostgreSQL: {ctx['postgresql_user'] or '<missing_user>'}@{ctx['postgresql_host']}/{ctx['postgresql_database'] or '<missing_db>'}")

            if ctx["missing"]:
                self.stdout.write(self.style.ERROR("Missing metadata:"))
                for item in ctx["missing"]:
                    self.stdout.write(f"  - {item}")

            self.stdout.write("")
            self.stdout.write("Planned command groups:")
            for group in ctx["command_groups"]:
                self.stdout.write(f"  {group['title']}:")
                for command in group["commands"]:
                    self.stdout.write(f"    {command}")

        self.stdout.write("")
        self.stdout.write("-" * 72)
        self.stdout.write(f"Shown: {shown}")
        self.stdout.write(f"Skipped non-Django/Python records: {skipped}")
