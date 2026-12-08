# PlazaPanel Phase 11 — Real Let's Encrypt / Certbot Integration

Phase 11 connects the SSL Manager to real Certbot/Nginx actions while keeping the same safety approach used for website and database provisioning.

## What changed

- Added `sslmanager/provisioning.py`.
- Added real SSL issuance through Certbot webroot mode.
- Added real SSL renewal through Certbot.
- Added HTTPS Nginx config rendering.
- Added Force HTTPS Nginx rewrite support.
- Added certificate path and expiry updates after issuance/renewal.
- Added safe failure behaviour when SSL provisioning is disabled.
- Added full task-log recording for success and failure.
- Added Phase 11 tests.

## New settings

Add these to your `.env` when you are ready to test in LXD or on a VPS:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
PLAZAPANEL_SSL_PROVISIONING_ENABLED=True
PLAZAPANEL_CERTBOT_EMAIL=you@example.com
PLAZAPANEL_CERTBOT_STAGING=True
PLAZAPANEL_CERTBOT_INCLUDE_WWW=True
```

Keep both provisioning flags `False` on your main Ubuntu desktop.

## Important safety note

Phase 11 still refuses to run Certbot unless both flags are enabled:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
PLAZAPANEL_SSL_PROVISIONING_ENABLED=True
```

For testing, keep `PLAZAPANEL_CERTBOT_STAGING=True` to avoid Let's Encrypt rate limits. Set it to `False` only when you are issuing a real certificate on a public VPS with valid DNS.

## Expected SSL workflow

1. Create a website record.
2. Provision the website on the server.
3. Make sure DNS points the domain to the VPS.
4. Create an SSL record.
5. Click **Issue Let's Encrypt SSL**.
6. PlazaPanel runs Certbot webroot mode.
7. PlazaPanel writes the HTTPS Nginx config.
8. PlazaPanel tests Nginx config and reloads Nginx.
9. PlazaPanel updates SSL status, certificate path, key path, and expiry date.

## Still not included

- Certificate file deletion/revocation.
- DNS-01 challenge.
- Apache SSL automation.
- Background task queue for long-running SSL tasks.
- Automatic scheduled renewal jobs inside PlazaPanel.

Certbot itself can still renew certificates using its system timer.
