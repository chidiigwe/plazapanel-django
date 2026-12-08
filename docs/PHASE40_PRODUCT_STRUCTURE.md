# PlazaPanel Phase 40 — Independent Installer + Product Structure

Phase 40 prepares PlazaPanel to become an independent VPS control panel while keeping the current live installation stable.

## Current live deployment

The current working live project remains:

```bash
/opt/plazapanel/plazapanel_phase1
```

The current systemd service remains pointed to that folder during Phase 40. This is intentional. Phase 40 does **not** rename or move the live app.

## Prepared product structure

Phase 40 creates the following directories:

```bash
/opt/plazapanel/app
/opt/plazapanel/releases
/opt/plazapanel/backups
/opt/plazapanel/installer
/opt/plazapanel/logs
/opt/plazapanel/config
```

These directories are preparation targets for future release migration and installer work.

## Why Phase 40 is preparation-only

The current live site is working. A direct move from `plazapanel_phase1` to `/opt/plazapanel/app` would require coordinated changes to:

- systemd service file;
- `.env` path;
- static file path;
- backup scripts;
- release/update scripts;
- rollback process.

To avoid breaking the working control panel, Phase 40 only prepares the product structure and adds audit tooling.

## New command

```bash
python manage.py phase40_product_structure_audit --strict
```

The command verifies:

- Phase 40 version metadata;
- production settings;
- prepared product directories;
- release documentation;
- release scripts;
- systemd service health;
- current live app path stability.

## Next phase

Phase 41 should build the first fresh-VPS installer. Phase 42 should build the update/rollback script. Only after both are tested should we migrate the live folder to `/opt/plazapanel/app`.
