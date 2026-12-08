# PlazaPanel Phase 27 — Backup Restore and Rollback

Phase 27 adds controlled restore support for successful backup records.

## Added

- Restore website files backups.
- Restore database backups.
- Restore full backup bundles containing website files and database dump.
- Optional pre-restore safety backups.
- Confirmation form requiring `RESTORE`.
- Admin/staff-only restore actions.
- Task-log entries for every restore attempt.
- Safe archive validation before extraction.
- Restore source path restriction to `PLAZAPANEL_BACKUP_ROOT`.

## Safety rules

- Only backups with status `Success` can be restored.
- Restore requires provisioning and backup provisioning flags.
- Restore source file must be under the configured backup root.
- File restore is restricted to the website document root under `PLAZAPANEL_WEB_ROOT`.
- Tar archives are validated to block absolute paths, path traversal, and device files.
- Database restore uses the stored database account password through `MYSQL_PWD`; passwords are not written to task logs.

## Recommended test flow

1. Create a website files backup.
2. Change a file in `public_html`.
3. Restore the files backup.
4. Confirm the original file returns.
5. Check Task Logs.
6. Confirm a pre-restore safety backup was created.
