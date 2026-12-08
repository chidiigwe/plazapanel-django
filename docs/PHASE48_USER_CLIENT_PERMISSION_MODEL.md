# Phase 48 — User and Client Permission Model

Phase 48 prepares PlazaPanel for safer multi-user and client-facing use.

This phase is audit-first. It does not change live permissions, roles, users, groups, object ownership, or querysets automatically.

## Target roles

- **Superuser / Owner**: full server control.
- **PlazaPanel Admin**: operational administrator with broad control.
- **PlazaPanel Staff**: support user with limited management access.
- **PlazaPanel Client**: client user who should only see and manage their own assigned resources.

## Required permission direction

Before PlazaPanel is opened to external clients:

1. Every resource should have an owner or assigned client.
2. Client dashboards must filter websites, databases, backups, SSL certificates, files, and task logs by ownership.
3. Destructive actions should remain admin/staff-only until client workflows are tested.
4. File manager access must be scoped to approved paths.
5. Task logs shown to clients should reveal only their own actions/resources.
6. Backup restore, site deletion, SSL issuance, and DB deletion must require elevated permission.

## Resources covered

- Websites
- Database accounts
- SSL certificates
- Backup jobs
- Task logs
- Server file browser
- Client portal
- Django admin access

## Phase 48 audit

Run:

```bash
python manage.py phase48_permission_audit --strict
```

The audit checks ownership fields, role readiness, view-layer access indicators, optional client portal paths, and admin safety settings.

## Important

This phase intentionally does not enforce permissions automatically. Enforcement should be done in a later implementation phase after confirming the current data model and desired client workflows.
