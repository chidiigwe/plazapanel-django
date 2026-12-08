from django.core.management.base import BaseCommand, CommandError
from djangoapps.worker import process_queue

class Command(BaseCommand):
    help = 'Process pending Django deployment jobs. Run using the root worker service.'
    def handle(self, *args, **options):
        try:
            process_queue()
        except ValueError as exc:
            raise CommandError(str(exc)) from exc
