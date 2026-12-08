# Phase 40 Notes

Phase 40 prepares PlazaPanel for independent installer and release management.

## Version

- PlazaPanel version: `0.1.0-mvp-rc24`
- Phase: `Phase 40`
- Stage: `Independent Installer + Product Structure`

## Scope

Safe preparation only:

- Adds `phase40_product_structure_audit` command.
- Adds product structure documentation.
- Adds release readiness scripts.
- Creates future product directories under `/opt/plazapanel`.
- Keeps the live app at `/opt/plazapanel/plazapanel_phase1`.

## Not included

- No database migrations.
- No live folder move.
- No systemd path change.
- No provisioning behavior change.
- No SSL, database, backup, or website workflow changes.

## Completion criteria

```bash
python manage.py phase40_product_structure_audit --strict
python manage.py check
systemctl status plazapanel --no-pager
```

All should pass.
