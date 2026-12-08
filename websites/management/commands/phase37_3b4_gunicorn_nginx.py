from __future__ import annotations

from pathlib import Path
import shlex
from datetime import datetime, timezone
from django.core.management.base import BaseCommand, CommandError
from websites.models import Website

def q(v): return shlex.quote(str(v))

def is_django_python_site(website):
    blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
    ]).lower()
    return any(k in blob for k in ["python", "django", "flask", "fastapi", "wsgi", "asgi"])

class Command(BaseCommand):
    help = "Phase 37.3B.4: Generate Gunicorn systemd service and Nginx config for a Django/Python website."

    def add_arguments(self, parser):
        parser.add_argument("--domain", required=True)
        parser.add_argument("--write-host-script")
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--container", default="django-pg01")
        parser.add_argument("--workers", default="3")
        parser.add_argument("--timeout", default="120")

    def handle(self, *args, **options):
        domain = options["domain"].strip().lower()
        try:
            website = Website.objects.get(domain=domain)
        except Website.DoesNotExist as exc:
            raise CommandError(f"Website not found: {domain}") from exc
        if not is_django_python_site(website):
            raise CommandError(f"{domain} is not marked as Django/Python.")

        container = options["container"].strip()
        workers = str(options["workers"]).strip()
        timeout = str(options["timeout"]).strip()
        system_user = (website.system_user or "").strip()
        if not system_user:
            raise CommandError("system_user is required.")

        app_root = (website.app_root or f"/home/{system_user}/apps/{domain}").rstrip("/")
        source_path = (website.source_path or f"{app_root}/source").rstrip("/")
        venv_path = (website.venv_path or f"{app_root}/env").rstrip("/")
        static_root = (website.static_root or f"{app_root}/staticfiles").rstrip("/")
        media_root = (website.media_root or f"{app_root}/media").rstrip("/")
        env_file = (website.env_file_path or f"{app_root}/.env").rstrip("/")
        wsgi_module = (website.django_wsgi_module or "core.wsgi:application").strip()
        service_name = (website.gunicorn_service_name or domain).strip()
        socket_path = (website.gunicorn_socket_path or f"/run/gunicorn/{domain}.sock").strip()
        service_file = f"/etc/systemd/system/{service_name}.service"
        nginx_available = f"/etc/nginx/sites-available/plazapanel-{domain}.conf"
        nginx_enabled = f"/etc/nginx/sites-enabled/plazapanel-{domain}.conf"

        service_content = f"""[Unit]
Description=Gunicorn for {domain}
After=network.target postgresql.service

[Service]
User={system_user}
Group={system_user}
WorkingDirectory={source_path}
EnvironmentFile={env_file}
RuntimeDirectory=gunicorn
RuntimeDirectoryMode=0755
ExecStart={venv_path}/bin/gunicorn {wsgi_module} --workers {workers} --timeout {timeout} --bind unix:{socket_path} --access-logfile {app_root}/logs/gunicorn-access.log --error-logfile {app_root}/logs/gunicorn-error.log
Restart=always
RestartSec=5
KillSignal=SIGQUIT
Type=simple

[Install]
WantedBy=multi-user.target
"""

        nginx_content = f"""server {{
    listen 80;
    server_name {domain};

    client_max_body_size 64M;
    access_log /var/log/nginx/{domain}.access.log;
    error_log /var/log/nginx/{domain}.error.log;

    location /static/ {{
        alias {static_root}/;
        expires 30d;
        add_header Cache-Control "public, max-age=2592000";
    }}

    location /media/ {{
        alias {media_root}/;
    }}

    location / {{
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_redirect off;
        proxy_pass http://unix:{socket_path};
    }}
}}
"""
        script = self.build_script(domain, container, system_user, app_root, source_path, venv_path, static_root, media_root, env_file, service_name, service_file, socket_path, nginx_available, nginx_enabled, service_content, nginx_content)

        self.stdout.write("PlazaPanel Phase 37.3B.4 Django Gunicorn/Nginx executor")
        self.stdout.write("-"*72)
        for label, val in [
            ("Domain", domain), ("Target container", container), ("System user", system_user),
            ("App root", app_root), ("Source path", source_path), ("Virtualenv", venv_path),
            ("WSGI", wsgi_module), ("Service", service_name), ("Service file", service_file),
            ("Socket", socket_path), ("Nginx available", nginx_available), ("Nginx enabled", nginx_enabled),
        ]:
            self.stdout.write(f"{label}: {val}")
        self.stdout.write("\nPlanned actions")
        for item in ["verify app prerequisites", "write Gunicorn systemd service", "write Nginx site config", "enable Nginx site", "daemon-reload", "enable/restart Gunicorn", "nginx -t", "reload Nginx", "local Host-header test"]:
            self.stdout.write(f"  - {item}")

        if options.get("write_host_script"):
            out = Path(options["write_host_script"])
            out.write_text(script)
            out.chmod(0o700)
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS(f"Wrote host runner script: {out}"))
        if options.get("execute"):
            raise CommandError("Direct --execute is disabled. Use --write-host-script and run the reviewed script on the LXD host.")
        self.stdout.write("\nDRY RUN ONLY. Use --write-host-script, pull it to host, review, then run it.")

    def build_script(self, domain, container, system_user, app_root, source_path, venv_path, static_root, media_root, env_file, service_name, service_file, socket_path, nginx_available, nginx_enabled, service_content, nginx_content):
        generated = datetime.now(timezone.utc).isoformat()
        return f"""#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel Phase 37.3B.4 host runner for {domain}
# Generates Gunicorn systemd service and Nginx reverse proxy only.
# Generated: {generated}

CONTAINER={q(container)}
DOMAIN={q(domain)}
SYSTEM_USER={q(system_user)}
APP_ROOT={q(app_root)}
SOURCE_PATH={q(source_path)}
VENV_PATH={q(venv_path)}
STATIC_ROOT={q(static_root)}
MEDIA_ROOT={q(media_root)}
ENV_FILE={q(env_file)}
SERVICE_NAME={q(service_name)}
SERVICE_FILE={q(service_file)}
SOCKET_PATH={q(socket_path)}
NGINX_AVAILABLE={q(nginx_available)}
NGINX_ENABLED={q(nginx_enabled)}

echo '== Verify app prerequisites'
lxc exec "$CONTAINER" -- bash -lc "test -d '$APP_ROOT'"
lxc exec "$CONTAINER" -- bash -lc "test -d '$SOURCE_PATH'"
lxc exec "$CONTAINER" -- bash -lc "test -x '$VENV_PATH/bin/python'"
lxc exec "$CONTAINER" -- bash -lc "test -x '$VENV_PATH/bin/gunicorn'"
lxc exec "$CONTAINER" -- bash -lc "test -f '$SOURCE_PATH/manage.py'"
lxc exec "$CONTAINER" -- bash -lc "test -f '$ENV_FILE'"

echo '== Ensure runtime directories and log files'
lxc exec "$CONTAINER" -- bash -lc "mkdir -p /run/gunicorn '$APP_ROOT/logs' '$STATIC_ROOT' '$MEDIA_ROOT'"
lxc exec "$CONTAINER" -- bash -lc "touch '$APP_ROOT/logs/gunicorn-access.log' '$APP_ROOT/logs/gunicorn-error.log'"
lxc exec "$CONTAINER" -- bash -lc "chown -R '$SYSTEM_USER:$SYSTEM_USER' '$APP_ROOT' /run/gunicorn"
lxc exec "$CONTAINER" -- bash -lc "chmod 755 /run/gunicorn"

echo '== Write Gunicorn systemd service'
lxc exec "$CONTAINER" -- bash -lc "cat > '$SERVICE_FILE' <<'EOF_SERVICE'
{service_content.rstrip()}
EOF_SERVICE
"

echo '== Write Nginx site config'
lxc exec "$CONTAINER" -- bash -lc "cat > '$NGINX_AVAILABLE' <<'EOF_NGINX'
{nginx_content.rstrip()}
EOF_NGINX
"

echo '== Enable Nginx site'
lxc exec "$CONTAINER" -- bash -lc "ln -sfn '$NGINX_AVAILABLE' '$NGINX_ENABLED'"

echo '== Reload systemd and restart Gunicorn'
lxc exec "$CONTAINER" -- systemctl daemon-reload
lxc exec "$CONTAINER" -- systemctl enable "$SERVICE_NAME"
lxc exec "$CONTAINER" -- systemctl restart "$SERVICE_NAME"

echo '== Check Gunicorn service'
lxc exec "$CONTAINER" -- systemctl status "$SERVICE_NAME" --no-pager

echo '== Test Nginx config and reload'
lxc exec "$CONTAINER" -- nginx -t
lxc exec "$CONTAINER" -- systemctl reload nginx

echo '== Local HTTP test through Nginx inside target container'
lxc exec "$CONTAINER" -- bash -lc "curl -I -H 'Host: $DOMAIN' http://127.0.0.1/"

echo 'Phase 37.3B.4 Gunicorn/Nginx runner completed.'
echo "Service file: $SERVICE_FILE"
echo "Nginx config: $NGINX_AVAILABLE"
"""
