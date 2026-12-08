
## Phase 31 — Generic Composer App Installer

- Added admin-only generic Composer/PHP installer.
- Added configurable web root support for Composer apps.
- Added optional Composer install, .env generation, writable path permissions, and Nginx regeneration.
- Updated version to 0.1.0-mvp-rc15.

# Changelog

## Phase 30.1 — Laravel Installer Hotfix and UI Stabilization

- Fixed Laravel installer `.ok` bug with backup task results.
- Added status-safe helpers for mixed report/ServerTask results.
- Normalized Laravel installer indentation to avoid live-edit `TabError`.
- Preserved Phase 30 stable sidebar/base layout.


## Phase 26 — Production Service Setup

- Added Gunicorn/systemd service setup for PlazaPanel.
- Added `scripts/configure_plazapanel_service.sh`.
- Added `python manage.py plazapanel_service_status`.
- Added Server → Panel Service dashboard page.
- `plazapanel_check` now reports the PlazaPanel service status.
- Updated version to `0.1.0-mvp-rc10`.


## 0.1.0-mvp-rc9 — Phase 25 · Laravel / Composer App Support

- Added admin-only Laravel / Composer application installer.
- Added upload ZIP workflow for Laravel apps.
- Added managed `.env` generation with database credentials.
- Added optional Composer install and Laravel migrations.
- Updated Nginx regeneration to allow Laravel `app/public` document roots.
- Added Laravel-safe permissions for `storage/` and `bootstrap/cache/`.


## 0.1.0-mvp-rc8.1 — Phase 24.1 · WordPress Installer Safety Fix

- Fixed WordPress installer extraction for legitimate `.htaccess` files included in WordPress packages.
- Continued blocking dangerous hidden files/folders such as `.env`, `.git`, `.github`, `.ssh`, `.aws`, and `.htpasswd`.
- After successful WordPress installation, the website record is marked as WordPress/PHP managed hosting.


## 0.1.0-mvp-rc8 — Phase 24 · WordPress Managed Installer

- Added admin-only managed WordPress installer.
- Added WordPress package download and safe extraction into website public_html.
- Added wp-config.php generation from PlazaPanel database credentials.
- Added optional pre-install backup and replace-existing-files option.
- Added WordPress install task logging.
- Prepared the project direction for future Joomla, Drupal, Laravel, and CodeIgniter managed installers.


## 0.1.0-mvp-rc7 — Phase 23 · PHP Version Manager

- Added PHP Version Manager page.
- Added installed PHP/FPM/socket detection.
- Added per-version PHP extension readiness.
- Added per-website PHP version field.
- Updated Nginx provisioning to use selected PHP-FPM socket.

# Changelog

## 0.1.0-mvp-rc6 — Phase 22 · Database Credential Tools

- Added admin-only database password reset.
- Added credential text download.
- Added database connection test action.
- Added task logging and password redaction for credential actions.
- Added tests for credential authorization, reset, and connection checks.


## 0.1.0-mvp-rc5 — Phase 21 Runtime Readiness Center

- Added Runtime Readiness Center at `/server/readiness/`.
- Added read-only checks for PHP, Python, Node.js, MariaDB, Nginx, Certbot, Composer, and archive tools.
- Added PHP extension checks for WordPress/Laravel/PHP hosting readiness.
- Added grouped readiness summaries and admin recommendations.
- Updated sidebar navigation with a Readiness section.


## 0.1.0-mvp-rc3 — Phase 20: Website Deployment Tools

- Added ZIP website deployment page.
- Added safe ZIP extraction into `public_html`.
- Added pre-deployment backup creation.
- Added replace-existing deployment option.
- Added deployment task logging.
- Added deployment safety tests.

# Changelog

## 0.1.0-mvp-rc2 — Phase 19

- Added Website File Manager Lite.
- Added safe upload/create/edit/delete actions inside website `public_html`.
- Added deployment information and PHP readiness checks on website pages.
- Added task logging for file-manager operations.
- Added path traversal and dangerous extension protections.
- Increased test coverage to 93 tests.


## 0.1.0-mvp-rc1 — Phase 18

First MVP release candidate.

### Included

- Authentication and account management
- Dashboard UI
- Server health metrics
- Task logs
- Website manager
- Safe website provisioning hooks
- Database manager
- MariaDB provisioning hooks
- SSL manager
- Certbot provisioning hooks
- Backup manager
- Real backup execution hooks
- Central command runner
- Permissions and roles
- VPS installer script
- Production hardening settings
- Version metadata and release documentation

### Safety

All destructive/real server automation remains disabled by default.

## Phase 27 — Backup Restore and Rollback

- Added real restore actions for files, database, and full backup records.
- Added restore confirmation page requiring `RESTORE`.
- Added optional safety backup before restore.
- Added safe archive validation and task logging for restore attempts.


## Phase 28 — Site Suspension and Maintenance Mode

- Replaced early suspension behavior that disabled the Nginx site with a managed maintenance/suspension page.
- Suspension now preserves website files, databases, and the original document root.
- Unsuspension regenerates the normal Nginx vhost using the existing runtime/PHP version settings.
- Added safer suspended-site Nginx rendering and a generated suspension page under each site directory.
- Suspension and unsuspension remain task-logged and admin-managed.


## Phase 29 — DNS Helper and Domain Guidance

- Added per-website DNS helper page.
- Added recommended A/CNAME records.
- Added Cloudflare and host reverse-proxy notes.
- Added verification commands for DNS and routing troubleshooting.
- Added advisory settings for public IP/container IP.
