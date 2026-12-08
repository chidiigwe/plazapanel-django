from __future__ import annotations

import json
import shlex
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from websites.models import Website


PHASE = "Phase 37.3B.6"
TITLE = "Django Deployment Status Sync + UI Buttons"


def q(value: str) -> str:
    return shlex.quote(str(value or ""))


def is_django_python_site(website: Website) -> bool:
    blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
    ]).lower()
    return any(keyword in blob for keyword in ["python", "django", "flask", "fastapi", "wsgi", "asgi"])


def website_by_domain(domain: str) -> Website:
    try:
        return Website.objects.get(domain=domain)
    except Website.DoesNotExist as exc:
        raise CommandError(f"Website not found: {domain}") from exc


def get_meta(website: Website, container_ip: str = "10.42.0.30") -> dict:
    domain = website.domain
    app_root = getattr(website, "app_root", "") or f"/home/{website.system_user}/apps/{domain}"
    source_path = getattr(website, "source_path", "") or f"{app_root}/source"
    venv_path = getattr(website, "venv_path", "") or f"{app_root}/env"
    static_root = getattr(website, "static_root", "") or f"{app_root}/staticfiles"
    media_root = getattr(website, "media_root", "") or f"{app_root}/media"
    env_file = getattr(website, "env_file_path", "") or f"{app_root}/.env"
    db_name = getattr(website, "postgresql_database_name", "") or ""
    db_user = getattr(website, "postgresql_database_user", "") or ""
    db_host = getattr(website, "postgresql_host", "") or "localhost"
    service = getattr(website, "gunicorn_service_name", "") or domain
    socket_path = getattr(website, "gunicorn_socket_path", "") or f"/run/gunicorn/{domain}.sock"
    nginx_available = f"/etc/nginx/sites-available/plazapanel-{domain}.conf"
    nginx_enabled = f"/etc/nginx/sites-enabled/plazapanel-{domain}.conf"
    apache_http = f"/etc/apache2/sites-available/{domain}.conf"
    apache_ssl = f"/etc/apache2/sites-available/{domain}-le-ssl.conf"
    status_json = f"{app_root}/.plazapanel_deployment_status.json"
    return {
        "domain": domain,
        "container": "django-pg01",
        "container_ip": container_ip,
        "system_user": website.system_user,
        "app_root": app_root,
        "source_path": source_path,
        "venv_path": venv_path,
        "static_root": static_root,
        "media_root": media_root,
        "env_file": env_file,
        "db_name": db_name,
        "db_user": db_user,
        "db_host": db_host,
        "service": service,
        "socket_path": socket_path,
        "nginx_available": nginx_available,
        "nginx_enabled": nginx_enabled,
        "apache_http": apache_http,
        "apache_ssl": apache_ssl,
        "status_json": status_json,
    }


def host_status_script(meta: dict) -> str:
    # JSON is assembled by shell carefully after status checks. This script is intended
    # to run on the LXD host where both Apache and lxc are available.
    return f'''#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel {PHASE} host status runner for {meta['domain']}
DOMAIN={q(meta['domain'])}
CONTAINER={q(meta['container'])}
CONTAINER_IP={q(meta['container_ip'])}
SYSTEM_USER={q(meta['system_user'])}
APP_ROOT={q(meta['app_root'])}
SOURCE_PATH={q(meta['source_path'])}
VENV_PATH={q(meta['venv_path'])}
STATIC_ROOT={q(meta['static_root'])}
MEDIA_ROOT={q(meta['media_root'])}
ENV_FILE={q(meta['env_file'])}
DB_NAME={q(meta['db_name'])}
DB_USER={q(meta['db_user'])}
DB_HOST={q(meta['db_host'])}
SERVICE_NAME={q(meta['service'])}
SOCKET_PATH={q(meta['socket_path'])}
NGINX_AVAILABLE={q(meta['nginx_available'])}
NGINX_ENABLED={q(meta['nginx_enabled'])}
APACHE_HTTP={q(meta['apache_http'])}
APACHE_SSL={q(meta['apache_ssl'])}
STATUS_JSON={q(meta['status_json'])}

ok() {{ echo "ok"; }}
fail() {{ echo "fail"; }}
check_host_file() {{ test -e "$1" && ok || fail; }}
check_container_path() {{ lxc exec "$CONTAINER" -- bash -lc "test -e '$1'" >/dev/null 2>&1 && ok || fail; }}
check_container_dir() {{ lxc exec "$CONTAINER" -- bash -lc "test -d '$1'" >/dev/null 2>&1 && ok || fail; }}
check_container_exec() {{ lxc exec "$CONTAINER" -- bash -lc "test -x '$1'" >/dev/null 2>&1 && ok || fail; }}
check_service_active() {{ lxc exec "$CONTAINER" -- systemctl is-active --quiet "$SERVICE_NAME" >/dev/null 2>&1 && ok || fail; }}
check_nginx() {{ lxc exec "$CONTAINER" -- nginx -t >/tmp/plazapanel-nginx-check.log 2>&1 && ok || fail; }}
check_local_http() {{ lxc exec "$CONTAINER" -- bash -lc "curl -fsSI -H 'Host: $DOMAIN' http://127.0.0.1/ >/dev/null" >/dev/null 2>&1 && ok || fail; }}
check_public_http() {{ curl -fsSI "http://$DOMAIN" >/dev/null 2>&1 && ok || fail; }}
check_public_https() {{ curl -fsSI "https://$DOMAIN" >/dev/null 2>&1 && ok || fail; }}
check_role() {{ lxc exec "$CONTAINER" -- sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER';" 2>/dev/null | grep -q 1 && ok || fail; }}
check_db() {{ lxc exec "$CONTAINER" -- sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME';" 2>/dev/null | grep -q 1 && ok || fail; }}
check_https_header() {{ if [ -f "$APACHE_SSL" ]; then grep -q 'RequestHeader set X-Forwarded-Proto "https"' "$APACHE_SSL" && ok || fail; else fail; fi; }}

USER_EXISTS=$(lxc exec "$CONTAINER" -- id "$SYSTEM_USER" >/dev/null 2>&1 && ok || fail)
APP_ROOT_EXISTS=$(check_container_dir "$APP_ROOT")
SOURCE_EXISTS=$(check_container_dir "$SOURCE_PATH")
MANAGE_EXISTS=$(check_container_path "$SOURCE_PATH/manage.py")
VENV_EXISTS=$(check_container_exec "$VENV_PATH/bin/python")
GUNICORN_EXISTS=$(check_container_exec "$VENV_PATH/bin/gunicorn")
ENV_EXISTS=$(check_container_path "$ENV_FILE")
STATIC_EXISTS=$(check_container_dir "$STATIC_ROOT")
MEDIA_EXISTS=$(check_container_dir "$MEDIA_ROOT")
DB_ROLE_EXISTS=$(check_role)
DB_EXISTS=$(check_db)
SERVICE_ACTIVE=$(check_service_active)
SOCKET_EXISTS=$(check_container_path "$SOCKET_PATH")
NGINX_AVAILABLE_EXISTS=$(check_container_path "$NGINX_AVAILABLE")
NGINX_ENABLED_EXISTS=$(check_container_path "$NGINX_ENABLED")
NGINX_VALID=$(check_nginx)
LOCAL_HTTP_OK=$(check_local_http)
APACHE_HTTP_EXISTS=$(check_host_file "$APACHE_HTTP")
APACHE_SSL_EXISTS=$(check_host_file "$APACHE_SSL")
PUBLIC_HTTP_OK=$(check_public_http)
PUBLIC_HTTPS_OK=$(check_public_https)
HTTPS_HEADER_OK=$(check_https_header)

cat > /tmp/plazapanel-status-${{DOMAIN}}.json <<EOF
{{
  "domain": "$DOMAIN",
  "checked_at": "$(date -Iseconds)",
  "target_container": "$CONTAINER",
  "target_container_ip": "$CONTAINER_IP",
  "system_user": "$SYSTEM_USER",
  "checks": {{
    "system_user_exists": "$USER_EXISTS",
    "app_root_exists": "$APP_ROOT_EXISTS",
    "source_exists": "$SOURCE_EXISTS",
    "manage_py_exists": "$MANAGE_EXISTS",
    "virtualenv_exists": "$VENV_EXISTS",
    "gunicorn_exists": "$GUNICORN_EXISTS",
    "env_file_exists": "$ENV_EXISTS",
    "static_root_exists": "$STATIC_EXISTS",
    "media_root_exists": "$MEDIA_EXISTS",
    "postgres_role_exists": "$DB_ROLE_EXISTS",
    "postgres_database_exists": "$DB_EXISTS",
    "gunicorn_service_active": "$SERVICE_ACTIVE",
    "gunicorn_socket_exists": "$SOCKET_EXISTS",
    "target_nginx_available_exists": "$NGINX_AVAILABLE_EXISTS",
    "target_nginx_enabled_exists": "$NGINX_ENABLED_EXISTS",
    "target_nginx_config_valid": "$NGINX_VALID",
    "target_local_http_ok": "$LOCAL_HTTP_OK",
    "host_apache_http_vhost_exists": "$APACHE_HTTP_EXISTS",
    "host_apache_ssl_vhost_exists": "$APACHE_SSL_EXISTS",
    "public_http_ok": "$PUBLIC_HTTP_OK",
    "public_https_ok": "$PUBLIC_HTTPS_OK",
    "https_forwarded_proto_header_ok": "$HTTPS_HEADER_OK"
  }}
}}
EOF

lxc file push "/tmp/plazapanel-status-${{DOMAIN}}.json" "$CONTAINER$STATUS_JSON"
lxc exec "$CONTAINER" -- chown "$SYSTEM_USER:$SYSTEM_USER" "$STATUS_JSON" >/dev/null 2>&1 || true
lxc exec "$CONTAINER" -- chmod 600 "$STATUS_JSON" >/dev/null 2>&1 || true

cat "/tmp/plazapanel-status-${{DOMAIN}}.json"
echo
echo "Status JSON written inside target container: $STATUS_JSON"
'''


def format_check(value: str) -> str:
    return "✅" if value == "ok" else "❌"


class Command(BaseCommand):
    help = "Phase 37.3B.6: Show/generate Django deployment status checks and host status runner."

    def add_arguments(self, parser):
        parser.add_argument("--domain", required=True, help="Website domain to inspect.")
        parser.add_argument("--container-ip", default="10.42.0.30", help="Target container IP used by host proxy.")
        parser.add_argument("--write-host-script", help="Write a host runner script that performs live checks.")
        parser.add_argument("--read-json", action="store_true", help="Read .plazapanel_deployment_status.json from local path if available (inside target only).")
        parser.add_argument("--import-json", help="Import a status JSON file and print a readable report.")

    def handle(self, *args, **options):
        domain = options["domain"].strip().lower()
        website = website_by_domain(domain)
        if not is_django_python_site(website):
            raise CommandError(f"{domain} is not marked as a Django/Python website.")

        meta = get_meta(website, container_ip=options["container_ip"])

        if options.get("import_json"):
            data = json.loads(Path(options["import_json"]).read_text())
            self.print_report(data)
            return

        self.stdout.write(self.style.MIGRATE_HEADING(f"PlazaPanel {PHASE} Django deployment status"))
        self.stdout.write("-" * 72)
        self.stdout.write(f"Domain: {meta['domain']}")
        self.stdout.write(f"Target container: {meta['container']} ({meta['container_ip']})")
        self.stdout.write(f"System user: {meta['system_user']}")
        self.stdout.write(f"App root: {meta['app_root']}")
        self.stdout.write(f"Service: {meta['service']}")
        self.stdout.write(f"Public HTTP vhost: {meta['apache_http']}")
        self.stdout.write(f"Public SSL vhost: {meta['apache_ssl']}")
        self.stdout.write("")

        if options.get("write_host_script"):
            path = Path(options["write_host_script"])
            path.write_text(host_status_script(meta))
            path.chmod(0o700)
            self.stdout.write(self.style.SUCCESS(f"Wrote host status runner: {path}"))
            self.stdout.write("Pull/run this on the LXD host, then review the JSON output.")
            return

        self.stdout.write("Planned live status checks:")
        checks = [
            "system user exists",
            "app root/source/manage.py exists",
            "virtualenv/gunicorn exists",
            ".env/static/media paths exist",
            "PostgreSQL role/database exist",
            "Gunicorn service active",
            "Gunicorn socket exists",
            "target Nginx config exists and nginx -t passes",
            "target local Host-header HTTP returns success",
            "host Apache HTTP/SSL vhosts exist",
            "public HTTP/HTTPS routes return success",
            "SSL vhost has X-Forwarded-Proto=https",
        ]
        for item in checks:
            self.stdout.write(f"  - {item}")
        self.stdout.write("")
        self.stdout.write("DRY RUN ONLY. Use --write-host-script, pull it to the host, and run it there.")

    def print_report(self, data: dict):
        self.stdout.write(self.style.MIGRATE_HEADING(f"Deployment status report for {data.get('domain')}"))
        self.stdout.write(f"Checked at: {data.get('checked_at', 'unknown')}")
        self.stdout.write(f"Target: {data.get('target_container')} ({data.get('target_container_ip')})")
        self.stdout.write("")
        for key, value in data.get("checks", {}).items():
            self.stdout.write(f"{format_check(value)} {key}: {value}")
