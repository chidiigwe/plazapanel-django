from django.core.management.base import BaseCommand, CommandError
from websites.models import Website
from websites.php_vhost import apply_php_version_to_vhost, PhpVhostError


class Command(BaseCommand):
    help = "Apply selected Website.php_version to matching Nginx vhost file(s)."

    def add_arguments(self, parser):
        parser.add_argument("--domain", help="Apply PHP version for one domain.")
        parser.add_argument("--all", action="store_true", help="Apply PHP version for all websites.")
        parser.add_argument("--dry-run", action="store_true", help="Inspect without writing files.")
        parser.add_argument("--skip-missing", action="store_true", help="Skip sites with no matching PHP vhost instead of failing.")

    def handle(self, *args, **options):
        domain = options.get("domain")
        apply_all = options.get("all")
        dry_run = options.get("dry_run")
        skip_missing = options.get("skip_missing")

        if not domain and not apply_all:
            raise CommandError("Use --domain example.com or --all")

        qs = Website.objects.all().order_by("domain")
        if domain:
            qs = qs.filter(domain=domain)

        if not qs.exists():
            raise CommandError("No matching website records found.")

        failures = []
        skipped = []

        for website in qs:
            try:
                result = apply_php_version_to_vhost(website, dry_run=dry_run)
                self.stdout.write(self.style.SUCCESS(f"{website.domain}: {result['message']}"))
                self.stdout.write(f"  socket: {result['socket']}")
                self.stdout.write(f"  changed: {result['changed']}")
                for item in result["inspected"]:
                    self.stdout.write(f"  - {item}")
            except PhpVhostError as exc:
                msg = str(exc)
                if skip_missing and ("No Nginx vhost file found" in msg or "no PHP fastcgi_pass" in msg):
                    skipped.append(f"{website.domain}: {msg}")
                    self.stdout.write(self.style.WARNING(f"SKIP {website.domain}: {msg}"))
                    continue
                failures.append(f"{website.domain}: {msg}")
                self.stdout.write(self.style.ERROR(f"{website.domain}: {msg}"))

        if skipped:
            self.stdout.write(self.style.WARNING(f"Skipped {len(skipped)} site(s)."))

        if failures:
            raise CommandError("; ".join(failures))
