# Phase 46 — SSL Manager Completion

Phase 46 adds readiness and audit tooling for PlazaPanel's SSL manager.

## Purpose

The goal is to verify that PlazaPanel has the structure needed to manage SSL certificates safely:

- SSL certificate model and fields
- SSL manager URLs
- SSL manager templates
- certbot / Let's Encrypt readiness
- Nginx configuration test
- certificate path safety
- renewal and force-HTTPS workflow references
- task logging references

## Safety

This phase is audit-first. It does **not** issue, renew, revoke, or modify live SSL certificates.

SSL operations affect public domains and Nginx vhosts, so manual workflow tests should be done first on a non-critical domain.

## Main command

```bash
python manage.py phase46_ssl_manager_audit --strict
```

## Readiness scripts

```bash
bash scripts/phase46_ssl_readiness.sh
bash scripts/phase46_ssl_snapshot.sh
```

## Notes

If `certbot` is missing, the audit may warn but should not fail. A fresh installer should include certbot, but an existing development container may not have it yet.

Future work after this phase should test issuing a certificate for a non-critical domain, renewing it, enabling HTTPS redirect, and confirming Nginx reload safety.
