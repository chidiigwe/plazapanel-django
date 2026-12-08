from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from websites.models import Website
from websites.file_manager_access import (
    get_app_root,
    get_source_root,
    is_protected_path,
    is_python_django_site,
    resolve_file_manager_root,
    suggested_client_public_root,
)


class FakeUser:
    def __init__(self, *, is_staff=False, is_superuser=False):
        self.is_staff = is_staff
        self.is_superuser = is_superuser
        self.is_authenticated = True


class Command(BaseCommand):
    help = "Phase 37.3B.7 audit for role-aware website file manager roots."

    def add_arguments(self, parser):
        parser.add_argument("--domain", required=True)
        parser.add_argument("--as-admin", action="store_true")
        parser.add_argument("--as-client", action="store_true")
        parser.add_argument("--create-client-public", action="store_true")
        parser.add_argument("--list", action="store_true")

    def handle(self, *args, **options):
        domain = options["domain"].strip()
        try:
            website = Website.objects.get(domain=domain)
        except Website.DoesNotExist as exc:
            raise CommandError(f"Website not found: {domain}") from exc

        as_admin = options["as_admin"] or not options["as_client"]
        user = FakeUser(is_staff=as_admin, is_superuser=as_admin)

        if options["create_client_public"]:
            suggested = suggested_client_public_root(website)
            if suggested:
                suggested.mkdir(parents=True, exist_ok=True)
                self.stdout.write(self.style.SUCCESS(f"Ensured client public root exists: {suggested}"))

        root_info = resolve_file_manager_root(website, user)

        self.stdout.write("PlazaPanel Phase 37.3B.7 file manager root audit")
        self.stdout.write("-" * 72)
        self.stdout.write(f"Domain: {website.domain}")
        self.stdout.write(f"Runtime: {getattr(website, 'runtime', '')} / {getattr(website, 'app_template', '')}")
        self.stdout.write(f"Is Django/Python: {'yes' if is_python_django_site(website) else 'no'}")
        self.stdout.write(f"Resolved role: {'admin/staff' if as_admin else 'client/user'}")
        self.stdout.write(f"Mode: {root_info.mode}")
        self.stdout.write(f"Root label: {root_info.root_label}")
        self.stdout.write(f"Root: {root_info.root}")
        self.stdout.write(f"Root exists: {'yes' if root_info.exists else 'no'}")
        self.stdout.write(f"Public only: {'yes' if root_info.public_only else 'no'}")
        self.stdout.write(f"Can access app root: {'yes' if root_info.can_access_app_root else 'no'}")
        self.stdout.write(f"App root: {get_app_root(website) or 'not resolved'}")
        self.stdout.write(f"Source root: {get_source_root(website) or 'not resolved'}")
        self.stdout.write(f"Suggested client root: {suggested_client_public_root(website) or 'not resolved'}")
        self.stdout.write(f"Warning: {root_info.warning}")

        if not root_info.exists:
            self.stdout.write(self.style.WARNING("Resolved root does not exist yet."))
            return

        if options["list"]:
            self.stdout.write("")
            self.stdout.write("Top-level entries")
            self.stdout.write("-" * 72)
            for child in sorted(root_info.root.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:80]:
                protected = "protected" if is_protected_path(child, root=root_info.root) else "ok"
                kind = "dir" if child.is_dir() else "file"
                self.stdout.write(f"[{kind:4}] [{protected:9}] {child.name}")
