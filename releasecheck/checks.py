from __future__ import annotations

import os
import re
import socket
import ssl
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from django.conf import settings
from django.db import connection


@dataclass
class ReadinessCheck:
    category: str
    name: str
    status: str
    detail: str = ""
    fix: str = ""


def make_check(category, name, condition, detail="", fix="", warn=False):
    if condition:
        return ReadinessCheck(category, name, "pass", detail, "")
    return ReadinessCheck(category, name, "warn" if warn else "fail", detail, fix)


def safe_read(path: Path) -> str:
    try:
        return path.read_text(errors="ignore")
    except Exception:
        return ""


def run_cmd(cmd, timeout=5):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode == 0, (p.stdout or p.stderr or "").strip()
    except Exception as exc:
        return False, str(exc)


def env_file():
    return Path(settings.BASE_DIR) / ".env"


def env_has(key):
    text = safe_read(env_file())
    return bool(re.search(rf"^\s*{re.escape(key)}\s*=", text, re.M))


def first_public_domain():
    ignored = {
        "*",
        "localhost",
        "127.0.0.1",
        "0.0.0.0",
        "[::1]",
    }

    for host in getattr(settings, "ALLOWED_HOSTS", []):
        if not host:
            continue

        host = str(host).strip()

        if host in ignored:
            continue

        if host.startswith("."):
            continue

        # Ignore plain IP addresses. We want a real public domain for SSL checks.
        parts = host.split(".")
        if len(parts) == 4 and all(part.isdigit() for part in parts):
            continue

        return host

    return ""


def environment_checks():
    checks = []
    env = env_file()
    checks.append(make_check("Environment", ".env file exists", env.exists(), str(env), "Create .env."))
    checks.append(make_check("Environment", "DEBUG disabled", settings.DEBUG is False, f"DEBUG={settings.DEBUG}", "Set DEBUG=False."))
    checks.append(make_check("Environment", "ALLOWED_HOSTS configured", bool(settings.ALLOWED_HOSTS) and settings.ALLOWED_HOSTS != ["127.0.0.1", "localhost"], str(settings.ALLOWED_HOSTS), "Set ALLOWED_HOSTS in .env."))
    checks.append(make_check("Environment", "CSRF_TRUSTED_ORIGINS configured", bool(settings.CSRF_TRUSTED_ORIGINS), str(settings.CSRF_TRUSTED_ORIGINS), "Set CSRF_TRUSTED_ORIGINS."))
    checks.append(make_check("Environment", "SECRET_KEY configured", bool(settings.SECRET_KEY and settings.SECRET_KEY != "change-me"), "SECRET_KEY present" if settings.SECRET_KEY else "Missing", "Set SECRET_KEY."))
    checks.append(make_check("Environment", "SESSION_COOKIE_SECURE enabled", bool(settings.SESSION_COOKIE_SECURE), str(settings.SESSION_COOKIE_SECURE), "Set SESSION_COOKIE_SECURE=True."))
    checks.append(make_check("Environment", "CSRF_COOKIE_SECURE enabled", bool(settings.CSRF_COOKIE_SECURE), str(settings.CSRF_COOKIE_SECURE), "Set CSRF_COOKIE_SECURE=True."))
    checks.append(make_check("Environment", "Correct env variable names present", env_has("DEBUG") and env_has("ALLOWED_HOSTS") and env_has("CSRF_TRUSTED_ORIGINS"), "DEBUG, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS", "Use corrected installer/env format."))
    return checks


def database_checks():
    checks = []
    db = settings.DATABASES["default"]
    engine = db.get("ENGINE", "")
    name = db.get("NAME", "")
    checks.append(make_check("Database", "Database engine configured", bool(engine), engine, "Configure DATABASES."))

    if "sqlite" in engine:
        db_path = Path(name)
        checks.append(make_check("Database", "SQLite database exists", db_path.exists(), str(db_path), "Run migrations."))
        checks.append(make_check("Database", "SQLite database writable", db_path.exists() and os.access(db_path, os.W_OK), str(db_path), "Fix db.sqlite3 ownership/permissions."))
        checks.append(make_check("Database", "SQLite parent directory writable", db_path.parent.exists() and os.access(db_path.parent, os.W_OK), str(db_path.parent), "Fix project directory ownership/permissions."))

    try:
        tables = connection.introspection.table_names()
        checks.append(make_check("Database", "Migrations applied", bool(tables), f"{len(tables)} tables found", "Run python manage.py migrate."))
        checks.append(make_check("Database", "Session table exists", "django_session" in tables, "django_session", "Run python manage.py migrate."))
    except Exception as exc:
        checks.append(ReadinessCheck("Database", "Database introspection", "fail", str(exc), "Check database connection."))
    return checks


def service_checks():
    checks = []
    ok, out = run_cmd(["systemctl", "is-active", "plazapanel"])
    checks.append(make_check("Services", "plazapanel.service active", ok and out == "active", out, "systemctl restart plazapanel."))
    ok, out = run_cmd(["systemctl", "is-active", "nginx"])
    checks.append(make_check("Services", "Nginx active", ok and out == "active", out, "systemctl restart nginx."))
    ok, out = run_cmd(["nginx", "-t"])
    nginx_permission_issue = (not ok) and ("Permission denied" in out or "/run/nginx.pid" in out)
    if nginx_permission_issue:
        checks.append(ReadinessCheck(
            "Services",
            "Nginx config valid",
            "warn",
            out,
            "The web dashboard runs as a non-root user. Verify with: nginx -t as root.",
        ))
    else:
        checks.append(make_check("Services", "Nginx config valid", ok, out, "Fix Nginx config."))

    try:
        with socket.create_connection(("127.0.0.1", 8000), timeout=3):
            sock_ok = True
    except Exception:
        sock_ok = False
    checks.append(make_check("Services", "Gunicorn reachable", sock_ok, "127.0.0.1:8000", "Check plazapanel.service and Gunicorn logs."))
    return checks


def ui_checks():
    checks = []
    base = Path(settings.BASE_DIR)
    templates = base / "templates"
    hits = []

    # Check only visible developer prose.
    # Ignore technical identifiers such as CSS class names, static filenames,
    # management command names, generated script names, and code snippets.
    if templates.exists():
        pat = re.compile(r"\bPhase\s+\d|\bPHASE\d", re.I)

        ignore_markers = (
            "class=",
            "href=",
            "src=",
            "{% static",
            "{% url",
            "<code>",
            "</code>",
            "manage.py",
            ".css",
            ".js",
            ".sh",
            "phase37_",
            "phase38_",
            "phase39_",
            "phase40_",
            "phase41_",
            "phase42_",
            "phase43_",
            "phase44_",
            "phase45_",
            "phase46_",
            "phase47_",
            "phase48_",
            "phase49_",
            "phase50_",
            "phase51_",
            "phase52_",
            "phase53_",
            "phase54_",
            "phase55_",
            "phase37-",
            "phase38-",
        )

        for template_path in templates.rglob("*.html"):
            content = safe_read(template_path)

            for i, line in enumerate(content.splitlines(), 1):
                stripped = line.strip()
                lowered = stripped.lower()

                if not pat.search(stripped):
                    continue

                # Ignore template comments.
                if lowered.startswith("<!--") or lowered.startswith("{#"):
                    continue

                # Ignore technical lines.
                if any(marker in lowered for marker in ignore_markers):
                    continue

                hits.append(f"{template_path.relative_to(base)}:{i}")
                break

    checks.append(make_check(
        "UI",
        "No visible phase notes in templates",
        not hits,
        ", ".join(hits[:10]) if hits else "No visible notes found",
        "Remove visible phase/developer language from template prose.",
        warn=True,
    ))

    css = base / "static" / "css" / "plazapanel.css"
    staticfiles_css = base / "staticfiles" / "css" / "plazapanel.css"

    checks.append(make_check(
        "UI",
        "Login input visibility CSS present",
        "Login/Auth Form Visibility Fix" in safe_read(css),
        str(css),
        "Add login form CSS fix.",
    ))

    checks.append(make_check(
        "UI",
        "Collected static CSS updated",
        "Login/Auth Form Visibility Fix" in safe_read(staticfiles_css),
        str(staticfiles_css),
        "Run collectstatic.",
        warn=True,
    ))

    return checks


def installer_checks():
    checks = []
    base = Path(settings.BASE_DIR)
    installer = base / "installer" / "install_plazapanel.sh"
    env_example = base / "installer" / "plazapanel.env.example"
    text = safe_read(installer)
    checks.append(make_check("Installer", "Installer script exists", installer.exists(), str(installer), "Restore installer script."))
    checks.append(make_check("Installer", "Installer env example exists", env_example.exists(), str(env_example), "Restore env example."))
    checks.append(make_check("Installer", "Installer writes DEBUG", "DEBUG=False" in text, "DEBUG=False", "Update installer .env block."))
    checks.append(make_check("Installer", "Installer writes ALLOWED_HOSTS", "ALLOWED_HOSTS=" in text, "ALLOWED_HOSTS", "Update installer .env block."))
    checks.append(make_check("Installer", "Installer writes CSRF_TRUSTED_ORIGINS", "CSRF_TRUSTED_ORIGINS=" in text, "CSRF_TRUSTED_ORIGINS", "Update installer .env block."))
    checks.append(make_check("Installer", "Installer fixes SQLite ownership", "db.sqlite3" in text and "chmod 664" in text, "db.sqlite3 ownership", "Add post-migration ownership fix."))
    return checks


def public_checks():
    checks = []
    domain = first_public_domain()
    if not domain:
        checks.append(ReadinessCheck("Public Access", "Public domain detected", "warn", "No public domain in ALLOWED_HOSTS", "Add public domain to ALLOWED_HOSTS."))
        return checks

    checks.append(ReadinessCheck("Public Access", "Public domain detected", "pass", domain, ""))

    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, 443), timeout=5) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert()
                not_after = cert.get("notAfter", "")
                expires = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                days = (expires - datetime.now(timezone.utc)).days
                checks.append(ReadinessCheck("Public Access", "HTTPS certificate reachable", "pass" if days > 14 else "warn", f"Expires in {days} days ({expires.date()})", "Renew certificate if needed."))
    except Exception as exc:
        checks.append(ReadinessCheck("Public Access", "HTTPS certificate reachable", "warn", str(exc), "Check DNS, host proxy, and SSL."))
    return checks


def run_all_checks():
    checks = []
    checks += environment_checks()
    checks += database_checks()
    checks += service_checks()
    checks += ui_checks()
    checks += installer_checks()
    checks += public_checks()
    return checks


def summarize(checks: Iterable[ReadinessCheck]):
    items = list(checks)
    total = len(items)
    passed = sum(c.status == "pass" for c in items)
    warnings = sum(c.status == "warn" for c in items)
    failed = sum(c.status == "fail" for c in items)
    return {
        "total": total,
        "passed": passed,
        "warnings": warnings,
        "failed": failed,
        "score": round((passed / total) * 100) if total else 0,
        "ready": failed == 0 and warnings == 0,
    }
