# PlazaPanel Deployment Guide

This guide is for installing PlazaPanel on a fresh VPS.

## Recommended VPS

- Ubuntu 24.04 LTS
- 2 GB RAM minimum
- 1 public IPv4 address
- DNS A record pointing `panel.example.com` to the VPS

## Installation from local source

Upload or copy the PlazaPanel project folder to the VPS, then run:

```bash
cd /path/to/plazapanel
sudo PANEL_DOMAIN=panel.example.com ADMIN_EMAIL=admin@example.com bash scripts/install_plazapanel.sh --local $(pwd)
```

The installer will:

1. install system packages;
2. create the `plazapanel` system user;
3. copy the project to `/opt/plazapanel/app`;
4. create `/opt/plazapanel/env`;
5. install Python dependencies;
6. create a production `.env` file;
7. run migrations;
8. collect static files;
9. configure Gunicorn through systemd;
10. configure Nginx as a reverse proxy;
11. enable the firewall.

## Create admin user

```bash
cd /opt/plazapanel/app
sudo -u plazapanel /opt/plazapanel/env/bin/python manage.py createsuperuser
```

## Enable HTTPS for the panel

Run this only after the DNS A record points to the VPS:

```bash
sudo certbot --nginx -d panel.example.com --non-interactive --agree-tos -m admin@example.com --redirect
```

## Service commands

```bash
sudo systemctl status plazapanel
sudo systemctl restart plazapanel
sudo journalctl -u plazapanel -f
sudo nginx -t
sudo systemctl reload nginx
```

## Updating PlazaPanel

From a new source folder:

```bash
sudo bash scripts/update_plazapanel.sh /path/to/new/source
```

## Provisioning safety flags

Real server actions require these `.env` flags:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
PLAZAPANEL_DB_PROVISIONING_ENABLED=True
PLAZAPANEL_SSL_PROVISIONING_ENABLED=True
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True
```

Keep them `False` until you are testing inside a disposable VPS or LXD container.

## Phase 17 production hardening additions

After Phase 17, production deployments should use a private admin URL and strict HTTPS settings.

Example `.env` additions:

```env
PLAZAPANEL_ADMIN_URL=plazapanel-admin-change-me/
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=False
SECURE_PROXY_SSL_HEADER=True
SECURE_REFERRER_POLICY=same-origin
SECURE_CONTENT_TYPE_NOSNIFF=True
SECURE_CROSS_ORIGIN_OPENER_POLICY=same-origin
```

Run the hardening check:

```bash
python manage.py plazapanel_check --strict
```

If strict mode fails, fix the reported items before exposing the panel publicly.

Backups must stay outside `MEDIA_ROOT`. Recommended:

```env
PLAZAPANEL_BACKUP_ROOT=/var/backups/plazapanel
```

Do not serve this directory directly through Nginx.
