# PlazaPanel Phase 24.1 — WordPress Installer Safety Fix

This patch fixes WordPress package extraction for legitimate WordPress `.htaccess` files.

## Changes

- Allows `.htaccess` files inside official WordPress packages.
- Still blocks dangerous hidden files/folders such as `.env`, `.git`, `.github`, `.ssh`, `.aws`, and `.htpasswd`.
- Keeps path traversal and absolute path protection.
- After a successful WordPress install, updates the website record to a managed WordPress/PHP profile:
  - Client category: WordPress Website
  - Runtime: PHP
  - App/template: WordPress
  - Site type: PHP
  - PHP enabled: Yes
- Version updated to `0.1.0-mvp-rc8.1`.

## Test target

Use this patch to retry WordPress installation for `russia.websiteplaza.net`.
