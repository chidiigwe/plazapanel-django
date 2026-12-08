# PlazaPanel Phase 10 — SSL Manager Data/UI Layer

Phase 10 adds SSL certificate records and management screens.

## Added

- `SSLCertificate` model
- SSL admin registration
- SSL list, create, detail, edit, and delete pages
- SSL dashboard counts and status filters
- Expiry tracking fields
- Auto-renew preference
- Force HTTPS preference
- Placeholder actions for Issue SSL, Renew SSL, and Force HTTPS
- Task-log entries for all SSL record actions
- Tests for SSL model and views

## Safety boundary

Phase 10 does **not** run Certbot and does **not** edit Nginx HTTPS redirects. Real Let’s Encrypt integration comes in Phase 11.
