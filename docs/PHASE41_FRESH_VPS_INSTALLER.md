# Phase 41 — Fresh VPS Installer Script

Phase 41 prepares PlazaPanel for installation on a fresh Ubuntu VPS. The current live deployment remains untouched and continues running from `/opt/plazapanel/plazapanel_phase1` until a later migration phase.

## Intended target

The installer is intended for:

- Ubuntu 24.04 LTS fresh VPS;
- root or sudo-capable user;
- a domain or subdomain pointed to the VPS;
- ports 80 and 443 open;
- no existing production hosting stack on the server.

## Installer goals

The installer prepares:

- system packages;
- Python virtual environment;
- MariaDB server;
- Nginx;
- PHP-FPM;
- Gunicorn service;
- PlazaPanel `.env` file;
- static files;
- database migrations;
- optional initial Django superuser prompt;
- systemd service registration;
- post-install checks.

## Production structure

The installer targets the future PlazaPanel product layout:

```bash
/opt/plazapanel/
├── app/
├── env/
├── releases/
├── backups/
├── installer/
├── logs/
└── config/
```

## Safety note

This phase only installs the installer files into the current project. Do not run `installer/install_plazapanel.sh` inside the live container unless you are intentionally rebuilding a fresh test system.
