# PlazaPanel Installer v2

Phase 30 provides a more complete installer for managed-hosting deployments.

## Install from local source

```bash
sudo PANEL_DOMAIN=panel.example.com \
  ADMIN_EMAIL=admin@example.com \
  PUBLIC_IP=203.0.113.10 \
  PROVISIONING_ENABLED=False \
  DB_PROVISIONING_ENABLED=False \
  SSL_PROVISIONING_ENABLED=False \
  BACKUP_PROVISIONING_ENABLED=True \
  bash scripts/install_plazapanel.sh --local /path/to/plazapanel_source
```

## Install managed-hosting server stack only

Inside an existing PlazaPanel container/VPS:

```bash
sudo PHP_VERSION=8.3 bash scripts/install_managed_hosting_stack.sh
```

This installs Nginx, MariaDB, PHP-FPM 8.3, PHP extensions, Composer, Certbot, and archive/deployment tools. It can also create or update the `plazapanel_admin` MariaDB admin user and write credentials to `.env`.

## Update an existing live container

```bash
sudo bash scripts/update_plazapanel.sh /tmp/plazapanel_update/plazapanel_phase30
```

The updater protects:

- `.env`
- `db.sqlite3`
- `env/`
- `media/`
- `staticfiles/`
- accidental nested phase folders

It also creates a code backup under `/root/plazapanel-update-backups/` before syncing.

## Verify release

```bash
sudo PROJECT_DIR=/opt/plazapanel/plazapanel_phase1 bash scripts/release_check.sh
```

## Service commands

```bash
systemctl status plazapanel --no-pager
systemctl restart plazapanel
journalctl -u plazapanel -f
```
