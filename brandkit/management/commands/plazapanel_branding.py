from django.core.management.base import BaseCommand

from brandkit.branding import get_branding, branding_config_path


class Command(BaseCommand):
    help = "Show PlazaPanel branding configuration."

    def handle(self, *args, **options):
        branding = get_branding()
        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("PlazaPanel Branding"))
        self.stdout.write(f"Config: {branding_config_path()}")
        self.stdout.write("")
        for key, value in branding.items():
            self.stdout.write(f"{key}: {value}")
