# PlazaPanel Phase 28 — Site Suspension and Maintenance Mode

Phase 28 turns website suspension into a real managed-hosting maintenance mode.

## What changed

- Suspended sites now keep their Nginx vhost enabled.
- The vhost is rewritten to serve a PlazaPanel-managed suspension page.
- Original website files, databases, and document-root settings are preserved.
- Unsuspending the site restores the normal Nginx config.
- PHP sites continue to use the selected PHP-FPM socket after unsuspension.
- All actions are task-logged.

## Safety

The suspension page is generated under:

```text
/var/www/plazapanel/<domain>/suspended/index.html
```

The original site remains under its normal document root, for example:

```text
/var/www/plazapanel/<domain>/public_html
```

or, for Laravel:

```text
/var/www/plazapanel/<domain>/app/public
```

## Live test

1. Open a provisioned website.
2. Click **Suspend / Maintenance Mode**.
3. Visit the public domain and confirm the suspension page appears.
4. Click **Unsuspend Website**.
5. Visit the domain and confirm the original site returns.
