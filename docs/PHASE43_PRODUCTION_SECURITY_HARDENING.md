# Phase 43 — Production Security Hardening

Phase 43 introduces security-hardening documentation, audit tooling, and draft policy files for PlazaPanel.

This phase is intentionally conservative. It does **not** automatically migrate the live `plazapanel` service from root to a dedicated system user, and it does **not** install sudoers or fail2ban rules automatically. Those changes are sensitive and should be tested in a clean container or fresh VPS before being applied to the live system.

## Added assets

- `phase43_security_audit` Django management command
- `scripts/phase43_security_readiness.sh`
- `scripts/phase43_permissions_snapshot.sh`
- `security/PLAZAPANEL_SUDOERS_DRAFT`
- `security/fail2ban_plazapanel.conf.example`

## Production hardening goals

1. Keep Django production security settings enabled.
2. Ensure `.env` and backup paths are not exposed.
3. Prepare a dedicated service-user model.
4. Prepare sudoers rules for narrowly-scoped provisioning commands.
5. Document fail2ban/rate-limit strategy.
6. Keep the current live PlazaPanel stable while security changes are staged.

## Why this phase is audit-first

PlazaPanel is a server control panel. A mistake in service user permissions or sudoers rules can break website provisioning, backups, SSL, database management, or file management. Phase 43 therefore installs the tooling and draft policies first; a later phase should test and activate these changes in a clean test environment.

## Recommended future migration path

1. Create a clean LXC test container.
2. Install PlazaPanel using the Phase 41 installer.
3. Apply the Phase 43 sudoers draft manually.
4. Change the systemd service to run as a dedicated `plazapanel` user.
5. Run all audit commands and provisioning tests.
6. Only then apply the same hardening pattern to the live container.
