from __future__ import annotations
import shlex, stat, subprocess
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from websites.models import Website

def is_django_python_site(website):
    blob = " ".join([str(getattr(website, n, "")) for n in ["runtime","app_template","django_project_name","django_project_module","django_wsgi_module"]]).lower()
    return any(k in blob for k in ["python","django","flask","fastapi","wsgi","asgi"])

def q(v): return shlex.quote(str(v))
def lxc_cmd(container, inner): return f"lxc exec {q(container)} -- bash -lc {q(inner)}"

def build_plan(website, container):
    user = website.system_user
    app_root = website.app_root or f"/home/{user}/apps/{website.domain}"
    source = website.source_path or f"{app_root}/source"
    venv = website.venv_path or f"{app_root}/env"
    req = website.requirements_path or f"{source}/requirements.txt"
    commands = [
        ("Check app root exists", lxc_cmd(container, f"test -d {q(app_root)}")),
        ("Check source path exists", lxc_cmd(container, f"test -d {q(source)}")),
        ("Create virtualenv if missing", lxc_cmd(container, f"test -x {q(venv)}/bin/python || python3 -m venv {q(venv)}")),
        ("Upgrade pip, wheel, setuptools", lxc_cmd(container, f"{q(venv)}/bin/pip install --upgrade pip wheel setuptools")),
        ("Install requirements if present", lxc_cmd(container, f"if test -f {q(req)}; then {q(venv)}/bin/pip install -r {q(req)}; else echo 'SKIPPED: requirements.txt not found at {req}'; fi")),
        ("Restore ownership", lxc_cmd(container, f"chown -R {q(user)}:{q(user)} {q(app_root)}")),
        ("Show Python version", lxc_cmd(container, f"{q(venv)}/bin/python --version")),
    ]
    return {"system_user": user, "app_root": app_root, "source_path": source, "venv_path": venv, "requirements_path": req, "commands": commands}

class Command(BaseCommand):
    help = "Phase 37.3B.2: create Django virtualenv and install requirements, dry-run by default."

    def add_arguments(self, parser):
        parser.add_argument("--domain", required=True)
        parser.add_argument("--container", default="django-pg01")
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--write-host-script")

    def handle(self, *args, **opts):
        domain = opts["domain"].strip().lower()
        container = opts["container"].strip()
        website = Website.objects.get(domain=domain)
        if not is_django_python_site(website):
            raise CommandError(f"{domain} is not marked as a Django/Python website.")
        if not website.system_user:
            raise CommandError("Missing system_user.")
        plan = build_plan(website, container)
        self.stdout.write("PlazaPanel Phase 37.3B.2 Django virtualenv/requirements executor")
        self.stdout.write("-"*72)
        for k in ["system_user","app_root","source_path","venv_path","requirements_path"]:
            self.stdout.write(f"{k.replace('_',' ').title()}: {plan[k]}")
        self.stdout.write("")
        if opts.get("write_host_script"):
            sp = Path(opts["write_host_script"])
            lines = ["#!/usr/bin/env bash","set -euo pipefail","",f"# PlazaPanel Phase 37.3B.2 host runner for {website.domain}",f"# Generated: {timezone.now().isoformat()}",""]
            for label, command in plan["commands"]:
                lines += [f"echo '== {label}'", command]
            lines += ["echo 'Phase 37.3B.2 host runner completed.'",""]
            sp.write_text("\n".join(lines))
            sp.chmod(sp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            self.stdout.write(self.style.SUCCESS(f"Wrote host runner script: {sp}"))
        self.stdout.write("Commands")
        for label, command in plan["commands"]:
            self.stdout.write(f"  # {label}")
            self.stdout.write(f"  {command}")
        if not opts["execute"]:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING("DRY RUN ONLY. Add --execute to run where lxc is available."))
            self.stdout.write("If LXD is only on the host, use --write-host-script and run that script on the host.")
            return
        self.stdout.write(self.style.WARNING("EXECUTING Phase 37.3B.2 commands..."))
        for label, command in plan["commands"]:
            self.stdout.write(f"== {label}")
            r = subprocess.run(command, shell=True, text=True, capture_output=True)
            if r.stdout: self.stdout.write(r.stdout.rstrip())
            if r.stderr: self.stderr.write(r.stderr.rstrip())
            if r.returncode != 0: raise CommandError(f"Command failed ({label}): {command}")
        self.stdout.write(self.style.SUCCESS("Phase 37.3B.2 completed successfully."))
