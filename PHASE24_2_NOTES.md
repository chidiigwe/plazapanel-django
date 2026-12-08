# PlazaPanel Phase 24.2 — WordPress Install Hardening

This hotfix hardens the WordPress managed installer after live SSDNodes/LXD testing.

## Fixes

- WordPress installs now apply safe ownership and permissions after extraction and `wp-config.php` generation.
- WordPress files are assigned to `www-data:www-data` when the user/group exists.
- Directories are set to `755`.
- Files are set to `644`.
- `wp-config.php` is set to `640`.
- Nginx PHP blocks now use the selected website PHP-FPM socket instead of the old generic `/run/php/php-fpm.sock`.
- Existing websites can now use the admin-only **Regenerate Nginx Config** action to rewrite the vhost using the selected PHP version.

## Live issue fixed

The live WordPress test revealed two server-side issues:

1. The older site vhost used `/run/php/php-fpm.sock` instead of `/run/php/php8.3-fpm.sock`.
2. PHP-FPM could not read `wp-config.php` because permissions were too restrictive.

Phase 24.2 folds both fixes into PlazaPanel.
