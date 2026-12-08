# Phase 33 — Client Website Access Permissions

Adds client website assignment and permission foundations.

## Features

- WebsiteAccess model
- Assign users to websites
- Client-safe "My Websites" pages
- Client support-request website choices restricted to assigned websites
- Staff access management pages
- Management command: `plazapanel_access_check`

## Apply

```bash
bash scripts/apply_phase33_access.sh /opt/plazapanel/plazapanel_phase1
systemctl restart plazapanel
```
