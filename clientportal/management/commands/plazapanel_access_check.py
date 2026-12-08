from django.core.management.base import BaseCommand

from clientportal.models import WebsiteAccess


class Command(BaseCommand):
    help = "Show PlazaPanel website access assignment summary."

    def handle(self, *args, **options):
        self.stdout.write("PlazaPanel Website Access")
        self.stdout.write(f"Total access assignments: {WebsiteAccess.objects.count()}")
        self.stdout.write(f"Active assignments: {WebsiteAccess.objects.filter(is_active=True).count()}")
        for role, label in WebsiteAccess.Role.choices:
            self.stdout.write(f"  {label}: {WebsiteAccess.objects.filter(role=role, is_active=True).count()}")
