# PlazaPanel Phase 21 — Runtime Readiness Center

Phase 21 adds an admin-facing Runtime Readiness Center for managed hosting operations.

## Added

- New page: `/server/readiness/`
- Sidebar navigation item: `Readiness`
- Read-only checks for:
  - PHP runtime and PHP-FPM
  - PHP extensions such as `pdo_mysql`, `mysqli`, `mysqlnd`, `curl`, `mbstring`, `xml`, `zip`, `gd`, `intl`, `opcache`, and `fileinfo`
  - Composer
  - Python, pip, venv, Gunicorn, and Uvicorn
  - Node.js, npm, and PM2
  - MariaDB, `mysql`, and `mysqldump`
  - Nginx, Certbot, unzip, tar, and systemctl
- Grouped readiness summaries and recommendations
- Version updated to `0.1.0-mvp-rc5`

## Managed hosting purpose

This page is for Website Plaza staff/admins. It helps determine whether a VPS/container is ready to host:

- Static sites
- PHP sites
- WordPress/Joomla/Drupal
- Laravel/CodeIgniter/Composer apps
- Django/Flask/FastAPI apps
- Node.js apps later

It does not install, remove, start, stop, or modify services. It only checks what is present and suggests admin actions.
