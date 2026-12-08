# PlazaPanel Production Service Setup

PlazaPanel should not be run with Django's development server on a live domain. Use Gunicorn controlled by systemd.

## Configure service in the current LXD test container

```bash
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
bash scripts/configure_plazapanel_service.sh
```

The default test-container values are:

```text
PROJECT_DIR=/opt/plazapanel/plazapanel_phase1
VENV_DIR=/opt/plazapanel/plazapanel_phase1/env
APP_USER=root
APP_GROUP=root
BIND_ADDRESS=0.0.0.0:8000
```

## Custom values

```bash
PROJECT_DIR=/opt/plazapanel/plazapanel_phase1 \
VENV_DIR=/opt/plazapanel/plazapanel_phase1/env \
APP_USER=root \
APP_GROUP=root \
BIND_ADDRESS=0.0.0.0:8000 \
WORKERS=3 \
TIMEOUT=120 \
bash scripts/configure_plazapanel_service.sh
```

## Common commands

```bash
systemctl status plazapanel --no-pager
systemctl restart plazapanel
systemctl stop plazapanel
systemctl start plazapanel
journalctl -u plazapanel -f
```

## Verify from Django

```bash
python manage.py plazapanel_service_status
python manage.py plazapanel_check
```

## After code updates

```bash
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py plazapanel_version
systemctl restart plazapanel
systemctl status plazapanel --no-pager
```

## Managed-hosting note

This service setup keeps the panel online automatically after reboot. It does not yet implement a restricted sudo policy. That should be added before offering PlazaPanel as a hardened production panel for third-party client servers.
