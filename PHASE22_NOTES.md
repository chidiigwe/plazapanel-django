# PlazaPanel Phase 22 — Database Credential Tools

Phase 22 adds admin-only credential management tools for managed hosting support.

## Added

- Reset database user password from PlazaPanel
- Generate secure replacement password
- Update stored credential token
- Update real MariaDB user password when the database is provisioned and DB provisioning is enabled
- Show new password once after reset
- Download database credentials as a private text file
- Test database connection using stored credentials
- Task-log entries for password reset, credential download, and connection tests
- Admin-only protections for credential tools
- Password redaction in task logs

## Safety

- Non-staff users cannot reset/download/test credentials even if they own the database record.
- MariaDB updates still require `PLAZAPANEL_PROVISIONING_ENABLED=True` and `PLAZAPANEL_DB_PROVISIONING_ENABLED=True`.
- Passwords are never written to task commands.
- New passwords are displayed once after reset.

## Version

`PlazaPanel 0.1.0-mvp-rc6` — Phase 22 · Database Credential Tools
