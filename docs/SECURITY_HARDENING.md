# PlazaPanel Phase 17 Security Hardening

Phase 17 prepares PlazaPanel for public exposure on a VPS. It does not add new provisioning commands. It strengthens the application and deployment defaults around HTTPS, cookies, headers, admin routing, private files, and deployment checks.

## Production `.env` essentials

Use values like these on a real VPS:

```env
DEBUG=False
SECRET_KEY=use-a-long-random-secret
ALLOWED_HOSTS=panel.example.com
CSRF_TRUSTED_ORIGINS=https://panel.example.com
PLAZAPANEL_ADMIN_URL=plazapanel-admin-randomstring/

SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=False
SECURE_PROXY_SSL_HEADER=True
SECURE_REFERRER_POLICY=same-origin
SECURE_CONTENT_TYPE_NOSNIFF=True
SECURE_CROSS_ORIGIN_OPENER_POLICY=same-origin
```

Keep provisioning disabled until the server is ready:

```env
PLAZAPANEL_PROVISIONING_ENABLED=False
PLAZAPANEL_DB_PROVISIONING_ENABLED=False
PLAZAPANEL_SSL_PROVISIONING_ENABLED=False
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=False
```

## Admin URL

The default local admin URL remains:

```text
/admin/
```

For production, change it:

```env
PLAZAPANEL_ADMIN_URL=plazapanel-admin-7d92/
```

Then the Django admin becomes:

```text
https://panel.example.com/plazapanel-admin-7d92/
```

This is not a replacement for strong passwords, but it reduces automated noise against `/admin/`.

## HTTPS and HSTS

Only enable long HSTS after HTTPS works correctly. For early testing, you may use:

```env
SECURE_HSTS_SECONDS=3600
SECURE_HSTS_INCLUDE_SUBDOMAINS=False
SECURE_HSTS_PRELOAD=False
```

After the panel domain is stable over HTTPS, use:

```env
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=False
```

Do not enable preload until you fully understand the implications for all subdomains.

## Protected files

Backups, `.env`, `db.sqlite3`, and private server files must never be served by Nginx. The Phase 17 Nginx template denies common private paths and keeps backups outside the project media directory.

Recommended backup path:

```text
/var/backups/plazapanel
```

Do not put backups under:

```text
/opt/plazapanel/app/media
```

## Deployment check

Run this after deployment:

```bash
python manage.py plazapanel_check --strict
```

In production, strict mode fails if critical settings are unsafe.

## Firewall baseline

For a basic public VPS, start with:

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status verbose
```

Only open additional ports when PlazaPanel has a real need for them.

## What Phase 17 does not do

Phase 17 does not add email hosting, DNS clustering, reseller accounts, or new provisioning commands. It hardens the MVP so the next release-candidate phase can be tested more safely on a disposable VPS.
