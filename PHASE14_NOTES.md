# PlazaPanel Phase 14 — Safe Command Runner Cleanup

Phase 14 centralizes the safety layer used by all real server actions.

## Added

- `server/safety.py`
  - domain normalization and validation
  - MySQL identifier validation
  - safe path boundary checks
  - command-log password redaction
- Rebuilt `server/command_runner.py`
  - one approved command runner for real provisioning
  - no `shell=True`
  - executable allowlist
  - global provisioning gate
  - optional dry-run mode
  - sanitized command display for task logs
- Updated provisioning layers to use the central command runner:
  - website/Nginx commands
  - MariaDB `mysql` commands
  - Certbot commands
  - `mysqldump` backup commands
- Added Phase 14 tests for:
  - domain validation
  - MySQL identifier validation
  - path boundary enforcement
  - password redaction
  - disabled provisioning behavior
  - unapproved executable refusal
  - no-shell subprocess execution

## New environment option

```env
PLAZAPANEL_COMMAND_DRY_RUN=False
```

When set to `True`, approved commands return success without calling `subprocess.run`. This is useful for demonstrations, but it should remain `False` for real LXD/VPS testing.

## Safety reminder

Keep these disabled on your main Ubuntu desktop:

```env
PLAZAPANEL_PROVISIONING_ENABLED=False
PLAZAPANEL_DB_PROVISIONING_ENABLED=False
PLAZAPANEL_SSL_PROVISIONING_ENABLED=False
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=False
```

Enable real actions only inside an LXD test container or disposable VPS.

## Validation

Validated with:

```bash
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
```

Result:

```text
Ran 78 tests
OK
```
