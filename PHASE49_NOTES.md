# PlazaPanel Phase 49 — Client Portal Enforcement

Phase 49 adds the client-portal enforcement foundation for PlazaPanel.

This phase is intentionally safe-by-default:

- It does not change live users automatically.
- It does not create groups automatically.
- It does not rewrite existing views automatically.
- It does not remove admin access.
- It adds reusable enforcement helpers, audit tooling, documentation, and readiness scripts.

Recommended next step after install:

```bash
python manage.py phase49_client_portal_enforcement_audit --strict
python manage.py phase49_client_portal_enforcement_audit --create-groups
```

The `--create-groups` option creates the recommended Django groups:

- PlazaPanel Admin
- PlazaPanel Staff
- PlazaPanel Client

Use it only after confirming the audit output.
