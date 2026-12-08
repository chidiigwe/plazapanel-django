import json
from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Phase 37 read-only audit for PlazaPanel managed websites."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", help="Output JSON instead of text.")
        parser.add_argument("--verbose", action="store_true", help="Show detailed per-site diagnostics.")

    def handle(self, *args, **options):
        try:
            from websites.models import Website
        except Exception as exc:
            raise SystemExit(f"Could not import websites.models.Website: {exc}")

        sites = list(Website.objects.all().order_by("domain"))
        summary = {
            "total": len(sites),
            "active": 0,
            "suspended": 0,
            "disabled": 0,
            "provisioned": 0,
            "missing_document_root": 0,
            "nginx_available": 0,
            "nginx_enabled": 0,
            "ssl_enabled": 0,
        }

        results = []
        nginx_available_dir = Path("/etc/nginx/sites-available")
        nginx_enabled_dir = Path("/etc/nginx/sites-enabled")

        for site in sites:
            domain = str(getattr(site, "domain", "") or "")
            status = str(getattr(site, "status", "") or "")
            if status in summary:
                summary[status] += 1

            document_root = str(getattr(site, "document_root", "") or "")
            doc_path = Path(document_root) if document_root else None
            doc_exists = bool(doc_path and doc_path.exists())
            if not doc_exists:
                summary["missing_document_root"] += 1

            is_provisioned = bool(getattr(site, "is_provisioned", False))
            if is_provisioned:
                summary["provisioned"] += 1

            ssl_enabled = bool(getattr(site, "ssl_enabled", False))
            if ssl_enabled:
                summary["ssl_enabled"] += 1

            candidate_names = [
                f"plazapanel-{domain}.conf",
                f"{domain}.conf",
            ]
            nginx_available = [str(nginx_available_dir / n) for n in candidate_names if (nginx_available_dir / n).exists()]
            nginx_enabled = [str(nginx_enabled_dir / n) for n in candidate_names if (nginx_enabled_dir / n).exists()]

            if nginx_available:
                summary["nginx_available"] += 1
            if nginx_enabled:
                summary["nginx_enabled"] += 1

            results.append({
                "domain": domain,
                "status": status,
                "site_type": str(getattr(site, "site_type", "") or ""),
                "runtime": str(getattr(site, "runtime", "") or ""),
                "document_root": document_root,
                "document_root_exists": doc_exists,
                "is_provisioned": is_provisioned,
                "ssl_enabled": ssl_enabled,
                "nginx_available": nginx_available,
                "nginx_enabled": nginx_enabled,
                "system_user": str(getattr(site, "system_user", "") or ""),
            })

        payload = {"summary": summary, "websites": results}

        if options["json"]:
            self.stdout.write(json.dumps(payload, indent=2, default=str))
            return

        self.stdout.write(self.style.SUCCESS("PlazaPanel Phase 37 website provisioning audit"))
        self.stdout.write("-" * 72)
        for key, value in summary.items():
            self.stdout.write(f"{key.replace('_', ' ').title()}: {value}")

        if options["verbose"]:
            self.stdout.write("")
            self.stdout.write("Websites")
            self.stdout.write("-" * 72)
            for item in results:
                status_label = "OK" if item["document_root_exists"] else "CHECK"
                self.stdout.write(f"[{status_label}] {item['domain']}")
                self.stdout.write(f"  Status: {item['status']}")
                self.stdout.write(f"  Type/runtime: {item['site_type']} / {item['runtime']}")
                self.stdout.write(f"  Document root: {item['document_root']} ({'exists' if item['document_root_exists'] else 'missing'})")
                self.stdout.write(f"  Provisioned: {item['is_provisioned']}")
                self.stdout.write(f"  SSL enabled: {item['ssl_enabled']}")
                self.stdout.write(f"  Nginx available: {', '.join(item['nginx_available']) or 'missing'}")
                self.stdout.write(f"  Nginx enabled: {', '.join(item['nginx_enabled']) or 'missing'}")
