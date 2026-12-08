from pathlib import Path

from django.core.management.base import BaseCommand

from serverfiles.safety import allowed_roots, list_directory, resolve_server_path


class Command(BaseCommand):
    help = "Audit Phase 38.0 server file manager roots."

    def add_arguments(self, parser):
        parser.add_argument("--path", default="/home")
        parser.add_argument("--list", action="store_true")

    def handle(self, *args, **options):
        self.stdout.write("PlazaPanel Phase 38.0 Server File Manager audit")
        self.stdout.write("-" * 72)
        self.stdout.write("Allowed roots:")
        for root in allowed_roots():
            self.stdout.write(f"  - {root} ({'exists' if root.exists() else 'missing'})")
        path = resolve_server_path(options["path"])
        self.stdout.write(f"Resolved path: {path}")
        self.stdout.write(f"Exists: {path.exists()}")
        self.stdout.write(f"Directory: {path.is_dir()}")
        if options["list"] and path.is_dir():
            self.stdout.write("\nTop-level entries")
            self.stdout.write("-" * 72)
            for item in list_directory(path)[:80]:
                kind = "dir " if item.is_dir else "file"
                flag = "sensitive" if item.sensitive else "ok"
                self.stdout.write(f"[{kind}] [{flag:9}] {item.mode} {item.owner}:{item.group} {item.path}")
