from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Audit Phase 38.2 server file manager safety/task logging files."

    def handle(self, *args, **options):
        self.stdout.write("PlazaPanel Phase 38.2 Server File Manager Safety audit")
        self.stdout.write("-" * 72)
        checks = [
            "serverfiles/phase38_2.py",
            "templates/serverfiles/backups.html",
            "templates/serverfiles/delete_confirm.html",
            "templates/serverfiles/safety_notice.html",
            "static/css/phase38_2_serverfiles.css",
        ]
        for path in checks:
            p = Path(path)
            self.stdout.write(f"{'OK' if p.exists() else 'MISSING'}: {path}")
        root = Path('/root/plazapanel-serverfile-backups')
        self.stdout.write(f"Backup root: {root} ({'exists' if root.exists() else 'will be created on first backup'})")
