from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from websites.models import Website
from websites.lxd_file_manager import resolve_lxd_root, remote_list, LXDFileManagerError


class Command(BaseCommand):
    help = 'Audit the Phase 37.3B.7.1 LXD-aware Django file manager connector.'

    def add_arguments(self, parser):
        parser.add_argument('--domain', required=True)
        parser.add_argument('--as-admin', action='store_true')
        parser.add_argument('--as-client', action='store_true')
        parser.add_argument('--live', action='store_true', help='Attempt live lxc list from this environment.')

    def handle(self, *args, **options):
        try:
            website = Website.objects.get(domain=options['domain'])
        except Website.DoesNotExist as exc:
            raise CommandError(f'Website not found: {options["domain"]}') from exc

        class DummyUser:
            is_staff = bool(options['as_admin'] or not options['as_client'])
            is_superuser = bool(options['as_admin'] or not options['as_client'])

        root = resolve_lxd_root(website, DummyUser())
        if not root:
            self.stdout.write('This is not a Django/Python LXD-managed site; local file manager applies.')
            return

        self.stdout.write('PlazaPanel Phase 37.3B.7.1 LXD file manager audit')
        self.stdout.write('-' * 72)
        self.stdout.write(f'Domain: {website.domain}')
        self.stdout.write(f'Container: {root.container}')
        self.stdout.write(f'Mode: {root.mode}')
        self.stdout.write(f'Label: {root.label}')
        self.stdout.write(f'Root: {root.root}')
        self.stdout.write(f'Public only: {root.public_only}')
        self.stdout.write(f'Warning: {root.warning}')

        if not options['live']:
            self.stdout.write('\nDRY RUN ONLY. Add --live to run lxc list from this environment.')
            return

        try:
            items, exists = remote_list(root)
        except LXDFileManagerError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(f'Root exists: {exists}')
        self.stdout.write('Top-level entries:')
        for item in items:
            if '/' not in item['relative_path']:
                kind = 'dir' if item['is_dir'] else 'file'
                self.stdout.write(f'  [{kind}] {item["relative_path"]}')
