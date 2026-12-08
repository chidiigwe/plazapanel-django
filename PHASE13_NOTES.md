# PlazaPanel Phase 13 — Real Backup Actions

Phase 13 adds real backup execution while keeping it behind explicit safety flags.

## Added

- Real website-file backups using Python `tarfile`
- Real database backups using `mysqldump` and gzip compression
- Full backup bundles containing website files and/or database dumps
- SHA-256 checksum calculation
- File-size detection
- Safe download handling
- Explicit `Run Backup Now` action
- Full task-log records for backup success/failure
- Backup status updates: running, success, failed
- Restore remains disabled for safety

## Safety flags

Real backup execution requires both flags:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True
```

Keep both disabled on your main Ubuntu desktop unless you are testing inside an LXD container or disposable VPS.

## Backup path

Backups are stored under:

```env
PLAZAPANEL_BACKUP_ROOT=/var/backups/plazapanel
```

Download is blocked unless the file is inside this backup root and the backup status is successful.

## Database backup note

Database backups use the database record credentials through `mysqldump`. The database password is passed through the `MYSQL_PWD` environment variable and is not stored in the task command log.

## Restore

Restore is intentionally still disabled in Phase 13. We will add restore only after backup creation, verification, and safeguards are stable.
