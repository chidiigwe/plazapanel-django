# PlazaPanel Phase 16 — VPS Installer Script

Phase 16 packages PlazaPanel for installation on a fresh Ubuntu/Debian VPS.

## Added

- `scripts/install_plazapanel.sh`
- `scripts/update_plazapanel.sh`
- `deploy/systemd/plazapanel.service.template`
- `deploy/nginx/plazapanel.conf.template`
- `deploy/env.production.example`
- `server.management.commands.plazapanel_check`
- Deployment documentation

## Important safety note

The installer keeps real provisioning disabled by default unless you explicitly enable it with environment variables.

Default production installer flags:

```env
PROVISIONING_ENABLED=False
DB_PROVISIONING_ENABLED=False
SSL_PROVISIONING_ENABLED=False
BACKUP_PROVISIONING_ENABLED=False
```

This means the panel can be installed safely before you enable real server changes.

## Local update workflow for Chidi

From your current project:

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

cp -r ~/Downloads/plazapanel_phase16/* .

pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
python manage.py runserver
```

Do not run `createsuperuser` again.

## Fresh VPS installation example

After copying the PlazaPanel source to a fresh Ubuntu 24.04 VPS:

```bash
cd /path/to/plazapanel
sudo PANEL_DOMAIN=panel.example.com ADMIN_EMAIL=admin@example.com bash scripts/install_plazapanel.sh --local $(pwd)
```

Then create your first admin user:

```bash
cd /opt/plazapanel/app
sudo -u plazapanel /opt/plazapanel/env/bin/python manage.py createsuperuser
```

## Health check

```bash
cd /opt/plazapanel/app
sudo -u plazapanel /opt/plazapanel/env/bin/python manage.py plazapanel_check
```

## Panel SSL

Only run this after DNS points to the VPS:

```bash
sudo certbot --nginx -d panel.example.com --non-interactive --agree-tos -m admin@example.com --redirect
```
