# Phase 30.1 — Laravel Installer Hotfix and UI Stabilization

This maintenance release packages fixes discovered during live testing on the SSDNodes/LXD PlazaPanel container.

## Fixes

- Fixes the Laravel installer bug where `execute_backup_job()` returns a `ServerTask`, not an object with `.ok`.
- Adds safe helper functions that support both `.ok` report objects and `ServerTask.status`.
- Fixes the same status handling around Laravel Nginx regeneration.
- Normalizes tabs to spaces in `websites/laravel.py` to avoid `TabError`.
- Keeps the stable Phase 30 sidebar/base template.

## Validation commands

```bash
cd /opt/plazapanel/plazapanel_phase1
source env/bin/activate
python -m py_compile websites/laravel.py
python manage.py check
python manage.py plazapanel_version
systemctl restart plazapanel
```

Expected version:

```text
PlazaPanel 0.1.0-mvp-rc14.1
Stage: Laravel Installer Hotfix and UI Stabilization
Build: Phase 30.1 · Laravel Installer Hotfix and UI Stabilization
```
