from django.core.management.base import BaseCommand

from core.version import (
    PLAZAPANEL_BUILD_LABEL,
    PLAZAPANEL_NAME,
    PLAZAPANEL_RELEASE_STAGE,
    PLAZAPANEL_VERSION,
)


class Command(BaseCommand):
    help = "Print PlazaPanel version information."

    def handle(self, *args, **options):
        self.stdout.write(f"{PLAZAPANEL_NAME} {PLAZAPANEL_VERSION}")
        self.stdout.write(f"Stage: {PLAZAPANEL_RELEASE_STAGE}")
        self.stdout.write(f"Build: {PLAZAPANEL_BUILD_LABEL}")
