# PlazaPanel Phase 15 — Permissions and Roles

Phase 15 adds the MVP permission boundary needed before PlazaPanel can be used by real clients.

## What changed

- Added `core/permissions.py` with reusable access helpers.
- Staff and superusers can see and manage all records.
- Normal client users are limited to resources they own.
- Website records are filtered by `created_by`.
- Database records are visible to the creator or to the owner of the assigned website.
- SSL records are visible to the creator or to the owner of the assigned website.
- Backup records are visible to the creator or to the owner of the linked website/database.
- Task logs are limited to the task creator for normal client users.
- Dashboard counts now respect the current user role.
- Form dropdowns for websites/databases now respect ownership boundaries.
- Added permission tests proving clients cannot open another user’s resources.

## Role rules

### Staff / superuser

Can view and manage all PlazaPanel resources on the VPS.

### Client / normal user

Can view and manage only resources connected to their account.

## Safety note

Phase 15 does not add new provisioning commands. It hardens access control around the existing website, database, SSL, backup, and task-log modules.

## Validation

Run:

```bash
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
```

Expected result in this build:

```text
Ran 85 tests
OK
```
