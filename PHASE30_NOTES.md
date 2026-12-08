# Phase 30 — Installer v2 and Managed Hosting Release Packaging

Phase 30 turns the working PlazaPanel MVP into a more repeatable managed-hosting release package.

## Added

- Installer v2 for Ubuntu 24.04 VPS/LXD environments.
- Managed hosting stack installer for PHP 8.3, MariaDB, Nginx, Composer, Certbot, archive tools, and database admin setup.
- Production update script with code backup and protected exclusions.
- Release check script for post-update verification.
- Cleanup script for accidental nested `plazapanel_phaseXX` source folders and `__pycache__` directories.
- Stable sidebar/base layout to prevent horizontal nav regressions.
- Updated release metadata: `0.1.0-mvp-rc14`.

## Operational principle

PlazaPanel is designed for Website Plaza managed hosting. Clients should not need to understand PHP versions, Composer, Gunicorn, Nginx, databases, DNS routing, or backups. Those details remain admin/staff tools.

## Important

This release does not remove the need for controlled testing. Use it first inside an LXD container or disposable VPS before installing on a client VPS.
