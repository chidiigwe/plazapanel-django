# PlazaPanel MVP Release Checklist

Use this before calling any build “ready for VPS testing.”

## Local code health

```bash
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
python manage.py plazapanel_check
python manage.py plazapanel_version
```

Expected result:

```text
System check identified no issues
Tests: OK
No production hardening failures detected for local/dev mode
```

## Manual dashboard review

Confirm these pages load:

- `/dashboard/`
- `/server/`
- `/websites/`
- `/databases/`
- `/ssl/`
- `/backups/`
- `/tasks/`
- `/accounts/profile/`
- `/accounts/password/`

## Safety flags for desktop development

Confirm in `.env`:

```env
PLAZAPANEL_PROVISIONING_ENABLED=False
PLAZAPANEL_DB_PROVISIONING_ENABLED=False
PLAZAPANEL_SSL_PROVISIONING_ENABLED=False
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=False
```

## LXD/VPS testing flags

Only inside LXD or disposable VPS:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
```

Then enable each feature one at a time:

```env
PLAZAPANEL_DB_PROVISIONING_ENABLED=True
PLAZAPANEL_SSL_PROVISIONING_ENABLED=True
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True
```

Do not enable everything at once during first testing.
