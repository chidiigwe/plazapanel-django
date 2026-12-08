# Phase 37 — Website Provisioning Finalization

## Goal

Make the Website Manager the operational centre of PlazaPanel managed hosting.

## New command

```bash
python manage.py phase37_website_audit
python manage.py phase37_website_audit --verbose
python manage.py phase37_website_audit --json
```

The audit is read-only. It checks website records, document roots, Nginx config presence, provisioning flag, SSL flag, and status counts.

## Safety

This phase does not delete, create, reload, or regenerate server resources. Existing PlazaPanel approved actions remain responsible for real server changes.
