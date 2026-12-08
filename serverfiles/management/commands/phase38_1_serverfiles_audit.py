from django.core.management.base import BaseCommand
from pathlib import Path

class Command(BaseCommand):
    help = 'Phase 38.1 audit for Server File Manager polish assets.'

    def handle(self, *args, **options):
        paths = [
            Path('templates/serverfiles/browser.html'),
            Path('templates/serverfiles/edit.html'),
            Path('static/css/phase38_1_serverfiles.css'),
        ]
        self.stdout.write('PlazaPanel Phase 38.1 Server File Manager polish audit')
        self.stdout.write('-' * 72)
        for p in paths:
            self.stdout.write(f'{"OK" if p.exists() else "MISSING"}: {p}')
        for p in [Path('/etc'), Path('/var'), Path('/home'), Path('/opt'), Path('/usr/local'), Path('/root')]:
            self.stdout.write(f'root {p}: {"exists" if p.exists() else "missing"}')
