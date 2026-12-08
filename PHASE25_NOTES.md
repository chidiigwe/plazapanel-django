# Phase 25 — Laravel / Composer App Support

Phase 25 adds an admin-only Laravel / Composer application installer for managed hosting.

## Features

- Upload a Laravel or Composer PHP application ZIP.
- Extract the project into `/var/www/plazapanel/<domain>/app`.
- Set the website document root to the Laravel `public/` directory.
- Generate/update `.env` with APP_URL, APP_KEY, database values, and managed-hosting defaults.
- Optional pre-install backup of the existing site.
- Optional replacement of existing Laravel app directory.
- Optional `composer install --no-dev --optimize-autoloader`.
- Optional `php artisan migrate --force`.
- Laravel-safe permissions for `storage/` and `bootstrap/cache/`.
- Regenerate Nginx config so the site serves from `app/public` and the selected PHP-FPM socket.
- Update website metadata to PHP/Laravel managed-hosting profile.
- Full task logging.

## Managed-hosting note

The Laravel installer is staff/admin-facing. Non-programmer clients should request deployment support through Website Plaza rather than managing Composer, `.env`, migrations, or Nginx settings themselves.
