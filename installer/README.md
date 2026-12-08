# PlazaPanel Fresh VPS Installer

This installer is for a fresh Ubuntu VPS. Do not run it on an existing PlazaPanel live server unless you are rebuilding from scratch.

## Basic usage on a fresh VPS

```bash
sudo bash installer/install_plazapanel.sh --domain panel.example.com --admin-email admin@example.com
```

## Common options

```bash
--domain DOMAIN              Public domain for PlazaPanel
--admin-email EMAIL          Initial admin email used for guidance
--app-root PATH              Default: /opt/plazapanel/app
--venv-root PATH             Default: /opt/plazapanel/env
--web-root PATH              Default: /var/www/plazapanel
--backup-root PATH           Default: /var/backups/plazapanel
--service-user USER          Default: plazapanel
--no-package-install         Skip apt package installation
--no-service-start           Do not start the systemd service
--dry-run                    Print actions without executing destructive commands
```

## After install

```bash
cd /opt/plazapanel/app
source /opt/plazapanel/env/bin/activate
python manage.py check
python manage.py phase41_installer_audit --strict
systemctl status plazapanel --no-pager
```
