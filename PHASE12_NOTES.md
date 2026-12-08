# PlazaPanel Phase 12 — Backup Manager Data/UI Layer

Phase 12 adds the Backup Manager data and interface layer. It is intentionally safe: it creates backup records and task-log entries, but it does not run `tar`, `mysqldump`, restore commands, or filesystem deletion.

## Added

- `BackupJob` model
- Backup admin registration
- Backup list page
- Backup create page
- Backup detail page
- Backup edit page
- Backup delete page
- Download action placeholder
- Restore action placeholder
- Backup search and filters
- Dashboard backup counts
- Task-log entries for backup actions
- Backup tests

## Backup types

- Website files
- Database
- Full backup

## Backup statuses

- Pending
- Running
- Success
- Failed
- Cancelled
- Restored

## Safety rules

Phase 12 does not execute real backup or restore commands. It only prepares the workflow.

Real backup creation will be added in Phase 13.

## Install/update from your current project

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

cp -r ~/Downloads/plazapanel_phase12/* .

pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
python manage.py runserver
```

Do not run `createsuperuser` again.
