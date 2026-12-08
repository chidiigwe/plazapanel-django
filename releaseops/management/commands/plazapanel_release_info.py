from django.core.management.base import BaseCommand
from releaseops.release_info import collect_release_info


class Command(BaseCommand):
    help = "Show PlazaPanel release packaging information."

    def handle(self, *args, **options):
        info = collect_release_info()
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("PlazaPanel Release Info"))
        self.stdout.write(f"Product: {info['product_name']}")
        self.stdout.write(f"Version: {info['product_version']}")
        self.stdout.write(f"Stage: {info['product_stage']}")
        self.stdout.write(f"Tagline: {info['product_tagline']}")
        self.stdout.write("")
        self.stdout.write(f"Project root: {info['project_root']}")
        self.stdout.write(f"Releases root: {info['releases_root']}")
        self.stdout.write(f"Installer: {info['installer_path']} ({'yes' if info['installer_exists'] else 'missing'})")
        self.stdout.write(f"Release script: {info['make_release_script']} ({'yes' if info['make_release_script_exists'] else 'missing'})")
        self.stdout.write(f"Checklist: {info['checklist_path']} ({'yes' if info['checklist_exists'] else 'missing'})")
        if info["git_short_hash"]:
            self.stdout.write(f"Git: {info['git_short_hash']}")
        self.stdout.write("")
        if info["readiness_ok"]:
            self.stdout.write(self.style.SUCCESS(f"Release readiness: PASS — {info['readiness_detail']}"))
        else:
            self.stdout.write(self.style.WARNING(f"Release readiness: REVIEW — {info['readiness_detail']}"))
        self.stdout.write("")
        self.stdout.write("Recent release archives:")
        if not info["archives"]:
            self.stdout.write("  No release archives found yet.")
        else:
            for archive in info["archives"]:
                self.stdout.write(f"  {archive['name']} — {archive['size_mb']} MB — {archive['path']}")
