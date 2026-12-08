# Phase 34 — Client User Creation and Website Assignment

Adds staff-only client user creation inside PlazaPanel.

## Features

- `/client/clients/`
- `/client/clients/new/`
- Create non-staff client users
- Optional immediate WebsiteAccess assignment
- Fixes admin plural label from "Website accesss"
- Keeps technical hosting controls staff-only

## Apply

```bash
bash scripts/apply_phase33_1_clients.sh /opt/plazapanel/plazapanel_phase1
systemctl restart plazapanel
```
