
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from websites.models import Website


def is_django_python_site(website):
    blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
    ]).lower()
    return any(k in blob for k in ["python", "django", "flask", "fastapi", "wsgi", "asgi"])


def safe_apache_name(domain):
    return "".join(ch for ch in domain.lower() if ch.isalnum() or ch in ".-")


class Command(BaseCommand):
    help = "Phase 37.3B.5: generate public Apache routing and optional Certbot SSL host runner."

    def add_arguments(self, parser):
        parser.add_argument("--domain", required=True)
        parser.add_argument("--container-ip", default="10.42.0.30")
        parser.add_argument("--write-host-script", default="")
        parser.add_argument("--issue-ssl", action="store_true")
        parser.add_argument("--skip-http-test", action="store_true")
        parser.add_argument("--skip-https-test", action="store_true")

    def handle(self, *args, **options):
        domain = options["domain"].strip().lower()
        container_ip = options["container_ip"].strip()
        try:
            website = Website.objects.get(domain=domain)
        except Website.DoesNotExist as exc:
            raise CommandError(f"No Website record found for {domain}") from exc
        if not is_django_python_site(website):
            raise CommandError(f"{domain} is not marked as a Django/Python website.")

        http_conf = f"/etc/apache2/sites-available/{safe_apache_name(domain)}.conf"
        ssl_conf = f"/etc/apache2/sites-available/{safe_apache_name(domain)}-le-ssl.conf"
        script = self.build_script(domain, container_ip, http_conf, ssl_conf, options["issue_ssl"], options["skip_http_test"], options["skip_https_test"])

        self.stdout.write(self.style.MIGRATE_HEADING("PlazaPanel Phase 37.3B.5 Public Routing + SSL"))
        self.stdout.write("-" * 72)
        self.stdout.write(f"Domain: {domain}")
        self.stdout.write(f"Target container IP: {container_ip}")
        self.stdout.write(f"Apache HTTP vhost: {http_conf}")
        self.stdout.write(f"Apache SSL vhost: {ssl_conf}")
        self.stdout.write(f"Issue SSL: {'yes' if options['issue_ssl'] else 'no'}")
        self.stdout.write("")
        self.stdout.write("Planned actions:")
        for item in [
            "enable Apache modules",
            "backup existing HTTP vhost",
            "write Apache HTTP reverse proxy vhost",
            "enable site, test config, reload Apache",
            "test HTTP route",
            "optionally run Certbot, patch HTTPS headers, and test HTTPS",
        ]:
            self.stdout.write(f"  - {item}")

        if options["write_host_script"]:
            path = Path(options["write_host_script"])
            path.write_text(script)
            path.chmod(0o700)
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS(f"Wrote host runner script: {path}"))
        else:
            self.stdout.write("")
            self.stdout.write("DRY RUN ONLY. Use --write-host-script to generate the host runner.")

    def build_script(self, domain, container_ip, http_conf, ssl_conf, issue_ssl, skip_http_test, skip_https_test):
        apache_name = safe_apache_name(domain)
        http_test = "" if skip_http_test else f"""
echo '== Test HTTP route'
curl -I 'http://{domain}'
"""
        ssl_block = ""
        if issue_ssl:
            https_test = "" if skip_https_test else f"""
echo '== Test HTTPS route'
curl -I 'https://{domain}'
"""
            ssl_block = f"""
echo '== Install Certbot if needed'
if ! command -v certbot >/dev/null 2>&1; then
    apt update
    apt install -y certbot python3-certbot-apache
fi

echo '== Run Certbot'
certbot --apache -d '{domain}' || true

echo '== Patch SSL vhost X-Forwarded-Proto=https'
if [ -f '{ssl_conf}' ]; then
    cp '{ssl_conf}' "/root/{domain}-le-ssl-before-phase37-3b5-$(date +%Y%m%d-%H%M%S).conf"
    python3 - <<'PY'
from pathlib import Path
p = Path("{ssl_conf}")
text = p.read_text()
text = text.replace('RequestHeader set X-Forwarded-Proto "http"', 'RequestHeader set X-Forwarded-Proto "https"')
if 'RequestHeader set X-Forwarded-Host "{domain}"' not in text and 'RequestHeader set X-Forwarded-Proto "https"' in text:
    text = text.replace('RequestHeader set X-Forwarded-Proto "https"', 'RequestHeader set X-Forwarded-Proto "https"\\n    RequestHeader set X-Forwarded-Host "{domain}"', 1)
p.write_text(text)
print("SSL proxy headers patched.")
PY
else
    echo "WARNING: SSL vhost not found at {ssl_conf}"
fi

apache2ctl configtest
systemctl reload apache2
{https_test}
"""
        return f"""#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel Phase 37.3B.5 host runner for {domain}
DOMAIN='{domain}'
CONTAINER_IP='{container_ip}'
HTTP_CONF='{http_conf}'

echo '== Enable required Apache modules'
a2enmod proxy proxy_http headers rewrite ssl

echo '== Backup existing HTTP vhost if present'
if [ -f "$HTTP_CONF" ]; then
    cp "$HTTP_CONF" "/root/{domain}-http-before-phase37-3b5-$(date +%Y%m%d-%H%M%S).conf"
fi

echo '== Write Apache HTTP reverse proxy vhost'
cat > "$HTTP_CONF" <<'EOF_APACHE'
<VirtualHost *:80>
    ServerName {domain}

    ProxyPreserveHost On
    ProxyRequests Off

    RequestHeader set X-Forwarded-Proto "http"
    RequestHeader set X-Forwarded-Host "{domain}"

    ProxyPass / http://{container_ip}/
    ProxyPassReverse / http://{container_ip}/

    ErrorLog ${{APACHE_LOG_DIR}}/{domain}_error.log
    CustomLog ${{APACHE_LOG_DIR}}/{domain}_access.log combined
</VirtualHost>
EOF_APACHE

echo '== Enable Apache site and reload'
a2ensite '{apache_name}.conf'
apache2ctl configtest
systemctl reload apache2
{http_test}
{ssl_block}
echo 'Phase 37.3B.5 public routing/SSL runner completed.'
echo "HTTP vhost: $HTTP_CONF"
if [ -f '{ssl_conf}' ]; then
    echo 'SSL vhost: {ssl_conf}'
fi
"""
