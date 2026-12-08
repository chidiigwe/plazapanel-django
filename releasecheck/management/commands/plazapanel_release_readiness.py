from django.core.management.base import BaseCommand
from releasecheck.checks import run_all_checks, summarize

class Command(BaseCommand):
    help = "Run PlazaPanel release readiness checks."

    def handle(self, *args, **options):
        checks = run_all_checks()
        summary = summarize(checks)

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("PlazaPanel Release Readiness"))
        self.stdout.write(f"Score: {summary['score']}% ({summary['passed']}/{summary['total']} passed)")
        self.stdout.write(f"Warnings: {summary['warnings']} | Failures: {summary['failed']}")
        self.stdout.write("")

        for check in checks:
            if check.status == "pass":
                label = self.style.SUCCESS("PASS")
            elif check.status == "warn":
                label = self.style.WARNING("WARN")
            else:
                label = self.style.ERROR("FAIL")

            self.stdout.write(f"[{label}] {check.category}: {check.name}")
            if check.detail:
                self.stdout.write(f"       {check.detail}")
            if check.fix and check.status != "pass":
                self.stdout.write(f"       Fix: {check.fix}")

        if summary["failed"]:
            raise SystemExit(1)
