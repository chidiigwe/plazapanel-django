# Phase 47 — Backup Scheduling

Phase 47 prepares PlazaPanel for automated backup schedules while keeping the live server safe.

This phase is audit-first. It does not install a cron job, systemd timer, or any automatic backup execution on the live system. The goal is to confirm that the existing backup manager, backup root, tooling, and future schedule examples are ready before scheduled backups are enabled.

## Scope

Phase 47 adds a backup scheduling audit command, readiness script, snapshot script, systemd timer/service examples, cron example, documentation, and notes.

## Not enabled automatically

The following are not enabled automatically: systemd backup timer, systemd backup service, `/etc/cron.d/plazapanel-backups`, automatic retention cleanup, or automatic database/website backup execution.

## Recommended future scheduling model

A safe production model should support daily, weekly, and monthly schedules; per-website backup policies; database-only, files-only, and full backup modes; retention policy by count and/or age; task-log entries; failure notifications; and restore compatibility.

## Manual verification

```bash
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
python manage.py phase47_backup_scheduling_audit --strict
```

Do not enable the example cron or systemd timer on a production server until a non-critical site has been tested end-to-end.
