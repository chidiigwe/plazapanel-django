# PlazaPanel Phase 31 — Generic Composer App Installer

Phase 31 adds a generic Composer/PHP app installer for managed hosting sites that are not Laravel but still use Composer.

## Adds

- Admin-only Install Composer App action.
- Upload generic Composer/PHP ZIP packages.
- Extract into `/var/www/plazapanel/<domain>/app`.
- Configurable web root such as `public`, `web`, or `public_html`.
- Generate `.env` with optional database credentials.
- Optional `composer install --no-dev --optimize-autoloader`.
- Optional writable paths, one per line.
- Apply PHP app permissions.
- Update website record to PHP / Custom app.
- Regenerate Nginx config to the selected web root.
- Task-log all actions.

## Intended use

Use this for custom Composer PHP apps, Symfony-style apps, small PHP applications, and other Composer projects where Laravel-specific `artisan` workflows are not required.
