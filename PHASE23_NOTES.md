# PlazaPanel Phase 23 — PHP Version Manager

Phase 23 adds admin-facing PHP version management for managed hosting.

## Added

- PHP Version Manager page at `/server/php-versions/`.
- Sidebar link: PHP Versions.
- Read-only detection of installed PHP versions.
- Read-only detection of PHP-FPM services and sockets.
- Per-version PHP extension readiness.
- Admin-facing `php_version` field on Website records.
- Website form now lets admins choose a PHP version.
- Website detail now shows selected PHP-FPM socket/service information.
- Nginx provisioning now writes the selected PHP-FPM socket instead of a generic socket.
- New migration: `websites.0005_phase23_php_version`.

## Managed hosting note

Clients should not normally choose PHP versions. Website Plaza staff should assign the correct PHP version based on the website/application requirement.

## Safety

This phase does not install or remove PHP versions. It detects installed versions and uses the selected version when writing Nginx configs.
