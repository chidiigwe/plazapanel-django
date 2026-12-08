# PlazaPanel Updater

Phase 42 adds the first safe update and rollback workflow for PlazaPanel.

Use only with trusted release archives.

Example dry run:

```bash
cd /opt/plazapanel/plazapanel_phase1
sudo updater/update_plazapanel.sh --release-archive /root/plazapanel-release.zip --dry-run
```

Example real update:

```bash
sudo updater/update_plazapanel.sh --release-archive /root/plazapanel-release.zip
```

The updater creates a pre-update backup in `/opt/plazapanel/backups/updates/`, stages the release in `/opt/plazapanel/releases/`, runs migrations/static collection/checks, restarts the service, and attempts rollback if a critical step fails.
