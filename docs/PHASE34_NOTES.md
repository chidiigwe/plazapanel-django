# Phase 34 Notes — Live PlazaPanel Finish Pass

## Purpose

Phase 34 focuses on finishing the live PlazaPanel MVP enough for internal managed-hosting use today.

This phase does not try to add many new features. It focuses on:

- production hardening;
- static file loading;
- safer environment settings;
- cleanup of confusing nested old phase folders;
- better readiness visibility;
- repeatable deployment from Windows Command Prompt and PuTTY.

## Confirmed live context

From the live server output:

```text
Container: plazapanel
IP: 10.42.0.191
Live project: /opt/plazapanel/plazapanel_phase1
Service: plazapanel.service
Gunicorn bind: 0.0.0.0:8000
Current version: 0.1.0-mvp-rc18
Current phase: Phase 34
```

## Issues observed before Phase 34

```text
DEBUG=True
Weak/default SECRET_KEY warning
SESSION_COOKIE_SECURE=False
CSRF_COOKIE_SECURE=False
SECURE_SSL_REDIRECT=False
HSTS not enabled
/static/css/plazapanel.css missing
/favicon.ico missing
SSL provisioning disabled
Old nested phase folder inside live project: plazapanel_phase20
```

## What this package changes

### 1. Settings hardening

The script appends a clearly marked `PHASE 34 LIVE HARDENING` block to `core/settings.py`.

The block reads security values from `.env`, including:

```env
DEBUG=False
SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=True
SECURE_HSTS_PRELOAD=False
```

### 2. Static CSS

Adds:

```text
static/css/plazapanel.css
```

and runs:

```bash
python manage.py collectstatic --noinput
```

### 3. Favicon

Adds:

```text
static/img/favicon.svg
```

If your templates request `/favicon.ico`, you may still need an Nginx alias or template update later. The SVG is included as a clean source favicon.

### 4. Backup first

Before patching, the installer creates:

```text
/root/plazapanel_phase34_backups/
```

with a full project tarball and database copy.

### 5. Optional nested old folder cleanup

The cleanup helper moves:

```text
/opt/plazapanel/plazapanel_phase1/plazapanel_phase20
```

to:

```text
/root/plazapanel_phase20_old_nested_<timestamp>
```

This is optional and should only be run after confirming the live service works.
