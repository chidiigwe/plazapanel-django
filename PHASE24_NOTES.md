# Phase 24 — WordPress Managed Installer

Phase 24 adds the first managed application installer to PlazaPanel. The installer is admin-first and designed for Website Plaza managed hosting.

## Added

- WordPress install page for each PHP website.
- Admin-only `Install WordPress` action.
- WordPress latest package download and safe extraction into `public_html`.
- `wp-config.php` generation using selected PlazaPanel database credentials.
- WordPress security salts generation.
- Optional backup before install.
- Optional clear/replace existing files before install.
- Task-log recording for WordPress installs.
- Install URL guidance: `/wp-admin/install.php`.

## Managed hosting direction

Phase 24 installs WordPress first, but the code is structured as the beginning of a broader managed app installer approach. Joomla, Drupal, Laravel, CodeIgniter, and other installers should be added as application recipes in later phases.

## Safety

- WordPress installer is staff/admin-only.
- Requires the website to be provisioned.
- Requires PHP to be enabled for the website.
- Requires a selected database assigned to the website.
- Requires the selected database to be provisioned.
- Does not log database passwords.
- Does not create the WordPress admin user yet; that remains in the browser installer.
