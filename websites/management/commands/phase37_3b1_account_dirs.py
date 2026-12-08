import os
import shlex
import shutil
import subprocess
from pathlib import PurePosixPath
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from websites.models import Website


SAFE_PATH_PREFIXES = ("/home/", "/srv/", "/opt/")


def is_django_python_site(website):
    blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
    ]).lower()
    return any(keyword in blob for keyword in ["python", "django", "flask", "fastapi", "wsgi", "asgi"])


def q(value):
    return shlex.quote(str(value))


def safe_abs_path(value, label):
    if not value:
        raise CommandError(f"{label} is missing.")
    text = str(PurePosixPath(str(value)))
    if not text.startswith(SAFE_PATH_PREFIXES):
        raise CommandError(f"{label} must stay under one of: {', '.join(SAFE_PATH_PREFIXES)}. Got: {text}")
    if ".." in PurePosixPath(text).parts:
        raise CommandError(f"{label} cannot contain '..'. Got: {text}")
    return text


def safe_username(value):
    if not value:
        raise CommandError("system_user is missing.")
    text = str(value).strip()
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
    if not set(text) <= allowed:
        raise CommandError("system_user can contain only letters, numbers, underscore, and hyphen.")
    if text.startswith("-"):
        raise CommandError("system_user cannot start with a hyphen.")
    if len(text) > 32:
        raise CommandError("system_user must be 32 characters or fewer.")
    return text


def try_create_task(title, status, output):
    try:
        from tasklog.models import ServerTask
    except Exception:
        return None
    try:
        fields = {f.name for f in ServerTask._meta.fields}
        data = {}
        if "title" in fields:
            data["title"] = title
        elif "name" in fields:
            data["name"] = title
        if "action" in fields:
            data["action"] = "django_account_dirs"
        if "status" in fields:
            status_value = status
            if hasattr(ServerTask, "Status"):
                status_value = getattr(ServerTask.Status, status.upper(), status)
            data["status"] = status_value
        if "output" in fields:
            data["output"] = output
        if "message" in fields:
            data["message"] = output[:1000]
        if "started_at" in fields:
            data["started_at"] = timezone.now()
        if "finished_at" in fields:
            data["finished_at"] = timezone.now()
        return ServerTask.objects.create(**data)
    except Exception:
        return None


class Command(BaseCommand):
    help = "Phase 37.3B.1: create Django/Python Linux user and app directories in the target LXD container. Dry-run by default."

    def add_arguments(self, parser):
        parser.add_argument("--domain", required=True, help="Website domain to prepare, e.g. testdjango.websiteplaza.net")
        parser.add_argument("--target-container", default="django-pg01", help="Target LXD container. Default: django-pg01")
        parser.add_argument("--execute", action="store_true", help="Actually run the commands. Without this, command is dry-run only.")
        parser.add_argument("--write-host-script", default="", help="Write commands to a host-runnable shell script path.")
        parser.add_argument("--verbose-output", action="store_true", help="Show stdout/stderr for executed commands.")

    def handle(self, *args, **options):
        domain = options["domain"].strip().lower()
        container = options["target_container"].strip()
        execute = options["execute"]
        host_script = options["write_host_script"].strip()
        verbose_output = options["verbose_output"]

        try:
            website = Website.objects.get(domain=domain)
        except Website.DoesNotExist:
            raise CommandError(f"No website record found for domain: {domain}")

        if not is_django_python_site(website):
            raise CommandError(f"{domain} is not marked as a Django/Python website.")

        system_user = safe_username(getattr(website, "system_user", ""))
        app_root = safe_abs_path(getattr(website, "app_root", "") or f"/home/{system_user}/apps/{domain}", "app_root")
        source_path = safe_abs_path(getattr(website, "source_path", "") or f"{app_root}/source", "source_path")
        static_root = safe_abs_path(getattr(website, "static_root", "") or f"{app_root}/staticfiles", "static_root")
        media_root = safe_abs_path(getattr(website, "media_root", "") or f"{app_root}/media", "media_root")
        logs_path = safe_abs_path(f"{app_root}/logs", "logs_path")
        backups_path = safe_abs_path(f"{app_root}/backups", "backups_path")

        for label, path in [
            ("source_path", source_path),
            ("static_root", static_root),
            ("media_root", media_root),
            ("logs_path", logs_path),
            ("backups_path", backups_path),
        ]:
            if not path.startswith(app_root.rstrip("/") + "/"):
                raise CommandError(f"{label} must stay under app_root ({app_root}). Got: {path}")

        commands = [
            f"lxc exec {q(container)} -- id -u {q(system_user)} || lxc exec {q(container)} -- adduser --disabled-password --gecos '' {q(system_user)}",
            f"lxc exec {q(container)} -- mkdir -p {q(source_path)}",
            f"lxc exec {q(container)} -- mkdir -p {q(static_root)}",
            f"lxc exec {q(container)} -- mkdir -p {q(media_root)}",
            f"lxc exec {q(container)} -- mkdir -p {q(logs_path)}",
            f"lxc exec {q(container)} -- mkdir -p {q(backups_path)}",
            f"lxc exec {q(container)} -- chown -R {q(system_user)}:{q(system_user)} {q(app_root)}",
        ]

        self.stdout.write(self.style.MIGRATE_HEADING("PlazaPanel Phase 37.3B.1 Django account/directories executor"))
        self.stdout.write("-" * 72)
        self.stdout.write(f"Domain: {domain}")
        self.stdout.write(f"Target container: {container}")
        self.stdout.write(f"System user: {system_user}")
        self.stdout.write(f"App root: {app_root}")
        self.stdout.write(f"Source path: {source_path}")
        self.stdout.write(f"Static root: {static_root}")
        self.stdout.write(f"Media root: {media_root}")
        self.stdout.write(f"Logs path: {logs_path}")
        self.stdout.write(f"Backups path: {backups_path}")
        self.stdout.write("")

        if host_script:
            script_lines = [
                "#!/usr/bin/env bash",
                "set -euo pipefail",
                "",
                f"# PlazaPanel Phase 37.3B.1 host runner for {domain}",
                f"# Generated: {datetime.utcnow().isoformat()}Z",
                "",
            ] + commands + [""]
            with open(host_script, "w", encoding="utf-8") as f:
                f.write("\n".join(script_lines))
            os.chmod(host_script, 0o700)
            self.stdout.write(self.style.SUCCESS(f"Wrote host runner script: {host_script}"))

        self.stdout.write(self.style.MIGRATE_HEADING("Commands"))
        for command in commands:
            self.stdout.write(f"  {command}")

        if not execute:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING("DRY RUN ONLY. Add --execute to run these commands."))
            self.stdout.write("If LXD is only available on the host, use --write-host-script and run that script on the host server.")
            return

        if shutil.which("lxc") is None:
            raise CommandError(
                "lxc command is not available in this environment. "
                "Run with --write-host-script /root/phase37_3b1_account_dirs.sh and execute that script on the host."
            )

        output_parts = []
        failures = []

        self.stdout.write("")
        self.stdout.write(self.style.WARNING("EXECUTION MODE ENABLED. Running commands now."))

        for command in commands:
            self.stdout.write(f"$ {command}")
            result = subprocess.run(command, shell=True, text=True, capture_output=True)
            out = (result.stdout or "").strip()
            err = (result.stderr or "").strip()
            if verbose_output or result.returncode != 0:
                if out:
                    self.stdout.write(out)
                if err:
                    self.stderr.write(err)
            output_parts.append(f"$ {command}\nRETURN={result.returncode}\nSTDOUT={out}\nSTDERR={err}\n")
            if result.returncode != 0:
                failures.append((command, result.returncode))

        output_text = "\n".join(output_parts)

        if failures:
            try_create_task(f"Django account/directories failed for {domain}", "failed", output_text)
            raise CommandError(f"{len(failures)} command(s) failed. First failure: {failures[0][0]}")

        try_create_task(f"Django account/directories prepared for {domain}", "success", output_text)

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Phase 37.3B.1 completed successfully."))
        self.stdout.write("Next executor phase can create the virtualenv and install requirements.")
