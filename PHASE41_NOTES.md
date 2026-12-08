# PlazaPanel Phase 41 — Fresh VPS Installer Script

Phase 41 introduces the first installable PlazaPanel VPS installer package. This phase prepares installer files and documentation inside the existing live project without running the installer on the live PlazaPanel container.

## Version

- PlazaPanel version: `0.1.0-mvp-rc25`
- Phase: `Phase 41`
- Stage: `Fresh VPS Installer Script`

## What this phase adds

- `installer/install_plazapanel.sh` — fresh Ubuntu VPS installer script.
- `installer/plazapanel.env.example` — production environment template.
- `installer/systemd/plazapanel.service.template` — systemd service template.
- `installer/nginx/plazapanel.conf.template` — Nginx reverse-proxy template.
- `installer/README.md` — installer usage guide.
- `docs/PHASE41_FRESH_VPS_INSTALLER.md` — Phase 41 documentation.
- `scripts/phase41_installer_readiness.sh` — local readiness runner.
- `dashboard.management.commands.phase41_installer_audit` — Django audit command.

## Safety rule

Do not run the fresh-VPS installer on the current live PlazaPanel container. It is designed for a fresh Ubuntu VPS or clean test LXC container.
