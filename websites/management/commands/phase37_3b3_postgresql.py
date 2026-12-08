import os
import re
import shlex
import secrets
import string
import subprocess
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from websites.models import Website

SAFE_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


def shell_quote(value):
    return shlex.quote(str(value))


def generate_password(length=32):
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))


def is_django_python_site(website):
    blob = " ".join([
        str(getattr(website, "runtime", "")),
        str(getattr(website, "app_template", "")),
        str(getattr(website, "django_project_name", "")),
        str(getattr(website, "django_project_module", "")),
        str(getattr(website, "django_wsgi_module", "")),
    ]).lower()
    return any(keyword in blob for keyword in ["python", "django", "flask", "fastapi", "wsgi", "asgi"])


def validate_identifier(value, label):
    if not value:
        raise CommandError(f"{label} is required.")
    if not SAFE_IDENTIFIER_RE.match(value):
        raise CommandError(
            f"Unsafe {label}: {value!r}. Use letters, numbers, and underscores only; must start with a letter or underscore."
        )


def build_context(website, password=None):
    if not is_django_python_site(website):
        raise CommandError(f"{website.domain} is not marked as a Django/Python site.")

    db_name = getattr(website, 'postgresql_database_name', '') or ''
    db_user = getattr(website, 'postgresql_database_user', '') or ''
    db_host = getattr(website, 'postgresql_database_host', '') or 'localhost'
    app_root = getattr(website, 'app_root', '') or ''
    system_user = getattr(website, 'system_user', '') or ''

    validate_identifier(db_name, 'PostgreSQL database name')
    validate_identifier(db_user, 'PostgreSQL database user')
    validate_identifier(system_user, 'system user')
    if not app_root:
        raise CommandError('App root is required before creating PostgreSQL credentials.')

    db_password = password or generate_password()
    password_file = f"{app_root.rstrip('/')}/.plazapanel_pg_password"

    return {
        'domain': website.domain,
        'target_container': 'django-pg01',
        'system_user': system_user,
        'app_root': app_root.rstrip('/'),
        'db_name': db_name,
        'db_user': db_user,
        'db_host': db_host,
        'db_password': db_password,
        'password_file': password_file,
    }


def build_host_script(ctx):
    c = ctx['target_container']
    db_user = ctx['db_user']
    db_name = ctx['db_name']
    db_password = ctx['db_password']
    password_file = ctx['password_file']
    system_user = ctx['system_user']

    # Values are validated/generated to avoid SQL/shell metacharacters for identifiers/password.
    return f'''#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel Phase 37.3B.3 host runner for {ctx['domain']}
# Creates/updates PostgreSQL role and database only.

DB_USER={shell_quote(db_user)}
DB_NAME={shell_quote(db_name)}
DB_PASSWORD={shell_quote(db_password)}
PASSWORD_FILE={shell_quote(password_file)}
SYSTEM_USER={shell_quote(system_user)}
CONTAINER={shell_quote(c)}

echo '== Confirm PostgreSQL is available'
lxc exec "$CONTAINER" -- bash -lc 'command -v psql >/dev/null || (echo "psql not found" >&2; exit 1)'

echo '== Create or update PostgreSQL role'
if lxc exec "$CONTAINER" -- sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" | grep -q 1; then
    echo "Role $DB_USER exists; updating password."
    lxc exec "$CONTAINER" -- sudo -u postgres psql -v ON_ERROR_STOP=1 -c "ALTER USER $DB_USER WITH PASSWORD '$DB_PASSWORD';"
else
    lxc exec "$CONTAINER" -- sudo -u postgres psql -v ON_ERROR_STOP=1 -c "CREATE USER $DB_USER WITH PASSWORD '$DB_PASSWORD';"
fi

echo '== Create PostgreSQL database if missing'
if lxc exec "$CONTAINER" -- sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1; then
    echo "Database $DB_NAME already exists."
else
    lxc exec "$CONTAINER" -- sudo -u postgres createdb -O "$DB_USER" "$DB_NAME"
fi

echo '== Apply ownership and privileges'
lxc exec "$CONTAINER" -- sudo -u postgres psql -v ON_ERROR_STOP=1 -c "ALTER DATABASE $DB_NAME OWNER TO $DB_USER;"
lxc exec "$CONTAINER" -- sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -c "GRANT ALL PRIVILEGES ON DATABASE $DB_NAME TO $DB_USER;"
lxc exec "$CONTAINER" -- sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -c "GRANT ALL ON SCHEMA public TO $DB_USER;"

echo '== Save generated DB password in protected app-root file'
lxc exec "$CONTAINER" -- bash -lc "printf '%s\\n' '$DB_PASSWORD' > '$PASSWORD_FILE' && chown '$SYSTEM_USER:$SYSTEM_USER' '$PASSWORD_FILE' && chmod 600 '$PASSWORD_FILE'"

echo '== Test database login'
lxc exec "$CONTAINER" -- bash -lc "PGPASSWORD='$DB_PASSWORD' psql -h localhost -U '$DB_USER' -d '$DB_NAME' -c 'SELECT 1;'"

echo 'Phase 37.3B.3 PostgreSQL runner completed.'
echo "Password file: $PASSWORD_FILE"
'''


class Command(BaseCommand):
    help = 'Phase 37.3B.3: create/update PostgreSQL user and database for a Django/Python website record.'

    def add_arguments(self, parser):
        parser.add_argument('--domain', required=True, help='Website domain to process.')
        parser.add_argument('--password', default='', help='Optional explicit database password. If omitted, one is generated.')
        parser.add_argument('--write-host-script', default='', help='Write a host-runner shell script to this path.')
        parser.add_argument('--execute', action='store_true', help='Execute the generated script immediately from this environment.')
        parser.add_argument('--show-password', action='store_true', help='Print the generated database password. Use with care.')

    def handle(self, *args, **options):
        domain = options['domain'].strip().lower()
        try:
            website = Website.objects.get(domain=domain)
        except Website.DoesNotExist:
            raise CommandError(f'No Website record found for domain: {domain}')

        password = options.get('password') or ''
        if password and not re.match(r'^[A-Za-z0-9]{16,128}$', password):
            raise CommandError('Password must be 16-128 characters using letters and numbers only for this guarded executor.')

        ctx = build_context(website, password=password or None)
        script = build_host_script(ctx)

        self.stdout.write('PlazaPanel Phase 37.3B.3 Django PostgreSQL executor')
        self.stdout.write('-' * 72)
        self.stdout.write(f"Domain: {ctx['domain']}")
        self.stdout.write(f"Target container: {ctx['target_container']}")
        self.stdout.write(f"System user: {ctx['system_user']}")
        self.stdout.write(f"App root: {ctx['app_root']}")
        self.stdout.write(f"PostgreSQL database: {ctx['db_name']}")
        self.stdout.write(f"PostgreSQL user: {ctx['db_user']}")
        self.stdout.write(f"PostgreSQL host: {ctx['db_host']}")
        self.stdout.write(f"Password file: {ctx['password_file']}")
        if options.get('show_password'):
            self.stdout.write(self.style.WARNING(f"Generated DB password: {ctx['db_password']}"))
        self.stdout.write('')

        if options.get('write_host_script'):
            out = Path(options['write_host_script'])
            out.write_text(script)
            out.chmod(0o700)
            self.stdout.write(self.style.SUCCESS(f'Wrote host runner script: {out}'))

        self.stdout.write('Planned actions')
        self.stdout.write('  - create/update PostgreSQL role')
        self.stdout.write('  - create database if missing')
        self.stdout.write('  - set owner and grants')
        self.stdout.write('  - save password to protected app-root file')
        self.stdout.write('  - test database login')
        self.stdout.write('')

        if options.get('execute'):
            if not options.get('write_host_script'):
                raise CommandError('For safety, use --write-host-script PATH together with --execute.')
            self.stdout.write(self.style.WARNING('Executing host runner script now...'))
            result = subprocess.run(['bash', options['write_host_script']], text=True, capture_output=True)
            self.stdout.write(result.stdout)
            if result.returncode != 0:
                self.stderr.write(result.stderr)
                raise CommandError(f'PostgreSQL executor failed with exit code {result.returncode}')
            self.stdout.write(self.style.SUCCESS('PostgreSQL executor completed successfully.'))
        else:
            self.stdout.write(self.style.WARNING('DRY RUN ONLY. Use --write-host-script, pull it to the host, review it, then run it.'))
