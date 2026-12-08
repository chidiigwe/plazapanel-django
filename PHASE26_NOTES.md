# Phase 26 — Production Service Setup

Phase 26 replaces the temporary `python manage.py runserver` workflow with a proper Gunicorn/systemd service setup for live LXD/VPS testing.

## Added

- `scripts/configure_plazapanel_service.sh`
- systemd service template with placeholders
- LXD/root service example for the current SSDNodes test container
- new management command: `python manage.py plazapanel_service_status`
- `plazapanel_check` now reports the `plazapanel.service` status
- new dashboard page: **Server → Panel Service**
- new URL: `/server/service-status/`
- updated version metadata to `0.1.0-mvp-rc10`

## Current SSDNodes/LXD test command

Inside the `plazapanel` container:

```bash
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
bash scripts/configure_plazapanel_service.sh
```

Then use:

```bash
systemctl status plazapanel --no-pager
systemctl restart plazapanel
journalctl -u plazapanel -f
```

## Update workflow after Phase 26

After applying new code inside the container, do not run Django development server. Use:

```bash
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py plazapanel_version
python manage.py plazapanel_check
systemctl restart plazapanel
```

## Notes

For the current LXD test container, the service runs as `root` because PlazaPanel is still directly performing managed-hosting provisioning actions. A future hardening phase should move to a dedicated `plazapanel` user with carefully scoped sudo rules.
