from django.core.management.base import BaseCommand

from clientportal.models import SupportRequest


class Command(BaseCommand):
    help = "Show PlazaPanel client portal/support request summary."

    def handle(self, *args, **options):
        self.stdout.write("PlazaPanel Client Portal")
        self.stdout.write(f"Total requests: {SupportRequest.objects.count()}")
        for status, label in SupportRequest.Status.choices:
            self.stdout.write(f"  {label}: {SupportRequest.objects.filter(status=status).count()}")
