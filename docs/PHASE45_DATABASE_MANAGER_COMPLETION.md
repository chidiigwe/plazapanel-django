# Phase 45 — Database Manager Completion

Phase 45 prepares PlazaPanel's database management layer for production use.

This phase is audit-first. It does not create, reset, drop, or restore any live database automatically.

## Goals

- Confirm MariaDB tooling is available.
- Confirm PlazaPanel database records are structurally valid.
- Confirm database model fields and password helper methods exist.
- Confirm database UI routes and templates are present.
- Confirm database-management code references safe provisioning concepts.
- Confirm database assets are ready before manual workflow tests.

## Manual workflows to test after this phase

1. Create a database for an existing website.
2. Confirm database/user creation in MariaDB.
3. Reset database password.
4. Confirm password is not printed in task logs.
5. Create a database backup.
6. Restore the database backup.
7. Delete a test database safely.
8. Confirm task logs are created for every database action.

## Safety notes

Do not test destructive database actions on a production client database. Use a temporary test site/database only.

The audit command is:

```bash
python manage.py phase45_database_manager_audit --strict
```
