from django.core.management.base import BaseCommand

from server.services import get_plazapanel_service_status


class Command(BaseCommand):
    help = "Print the PlazaPanel systemd service status."

    def handle(self, *args, **options):
        service = get_plazapanel_service_status()
        style = self.style.SUCCESS if service.is_active else self.style.WARNING
        self.stdout.write("PlazaPanel service status")
        self.stdout.write(f"Unit: {service.unit}")
        self.stdout.write(style(f"Status: {service.status}"))
        self.stdout.write(f"Description: {service.description}")
        if service.status == "systemctl-unavailable":
            self.stdout.write(self.style.WARNING("systemctl is not available in this environment."))
        elif service.status == "not-found":
            self.stdout.write(self.style.WARNING("plazapanel.service is not installed yet."))
            self.stdout.write("Install it with: sudo bash scripts/configure_plazapanel_service.sh")
