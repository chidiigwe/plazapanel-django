# Phase 32 — Managed Client Portal and Support Requests

Adds a managed-hosting client portal and support/change request workflow.

## Purpose

PlazaPanel is a managed hosting panel for Website Plaza. Most clients should not manage runtimes, Composer, Nginx, databases, or server commands directly. They should be able to request help safely.

## Features

- Client Portal
- Support/change requests
- Staff response field
- Status tracking
- Priority and request type
- Optional website association
- Client/staff visibility rules
- Admin management
- Sidebar link patch script

## Apply

After syncing files, run:

```bash
bash scripts/apply_phase32_clientportal.sh /opt/plazapanel/plazapanel_phase1
systemctl restart plazapanel
```
