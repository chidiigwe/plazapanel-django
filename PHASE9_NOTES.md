# PlazaPanel Phase 9 — Real MariaDB Provisioning

Phase 9 adds the first real MariaDB provisioning layer for database records created in Phase 8.

## What changed

- Added `databases/provisioning.py`
- Added `DatabaseAccount.provisioned_at`
- Added explicit `Provision in MariaDB` action on database detail pages
- Added explicit `Delete from MariaDB` action on database detail pages
- Kept `Delete Record Only` separate from real MariaDB deletion
- Added task logging for real MariaDB actions
- Added safe SQL generation using validated identifiers only
- Added test coverage for successful, disabled, and failed MariaDB provisioning
- Added fast test password hasher for `manage.py test` only

## Safety model

Real MariaDB actions are disabled unless both flags are enabled:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
PLAZAPANEL_DB_PROVISIONING_ENABLED=True
```

Keep both disabled on your main Ubuntu desktop unless you are testing inside an LXD container or a disposable VPS.

## MariaDB admin settings

Optional settings:

```env
PLAZAPANEL_MARIADB_ADMIN_USER=
PLAZAPANEL_MARIADB_ADMIN_PASSWORD=
PLAZAPANEL_MARIADB_HOST=localhost
PLAZAPANEL_MARIADB_PORT=3306
```

If the admin user/password are blank, PlazaPanel calls the `mysql` client without credentials. This can work when the panel process has local socket access to MariaDB. For production, we will later create a restricted provisioning user.

## Important

This phase does not accept raw SQL from browser input. It only runs approved actions:

- create database
- create user
- grant privileges
- drop database
- optionally drop user

Every action creates a `ServerTask` record.
