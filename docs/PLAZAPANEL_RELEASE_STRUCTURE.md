# PlazaPanel Release Structure Plan

## Target layout

```bash
/opt/plazapanel/
├── app/          # active app path in a future release
├── env/          # shared or release-specific virtual environment, depending on installer design
├── releases/     # versioned release packages
├── backups/      # pre-update and pre-migration backups
├── installer/    # installer and update scripts
├── logs/         # app/deployment logs
└── config/       # environment templates and deployment metadata
```

## Current live path

For now, the active app remains:

```bash
/opt/plazapanel/plazapanel_phase1
```

This is kept to avoid disrupting the running MVP.

## Future migration approach

A future phase should use this sequence:

1. Stop PlazaPanel.
2. Create a full source backup and database backup.
3. Copy current app into `/opt/plazapanel/releases/<version>/`.
4. Point `/opt/plazapanel/app` to the active release or copy the active release there.
5. Update systemd `WorkingDirectory` and `ExecStart`.
6. Run `manage.py check`, `migrate --plan`, `collectstatic`, and audits.
7. Restart PlazaPanel.
8. Roll back automatically if any health check fails.

## Installer goal

The final installer should allow:

```bash
bash install_plazapanel.sh
```

on a fresh Ubuntu VPS.

It should install system packages, create the app user, set up Python, Django, Gunicorn, MariaDB, PHP-FPM, Nginx/Apache integration, firewall rules, SSL options, and the first admin user.
