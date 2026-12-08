# PlazaPanel Phase 39 — Final MVP Launch Audit

Phase 39 turns the current working PlazaPanel installation into a formal MVP launch candidate.

## What this phase does

This phase adds a launch audit command:

```bash
python manage.py phase39_launch_audit --strict
```

The command checks:

- PlazaPanel version metadata
- `DEBUG`
- `ALLOWED_HOSTS`
- `CSRF_TRUSTED_ORIGINS`
- HTTPS/security settings
- static root
- web root
- backup root
- provisioning flags
- core URL names
- model smoke checks
- system services
- migration plan

## What this phase does not do

Phase 39 does not:

- create new database tables;
- modify backup/restore provisioning logic;
- create or delete websites;
- create or delete databases;
- issue SSL certificates;
- reorganize `/opt/plazapanel`.

Those larger productization items belong to Phase 40 and later.

## Expected result

After applying Phase 39, the following should pass:

```bash
python manage.py check
python manage.py phase39_launch_audit --strict
python manage.py test backups websites databases sslmanager tasklog -v 2
```

## External host check

If PlazaPanel is inside an LXC container and public traffic is proxied from the main host, confirm the public host blocks common scanner paths:

```bash
curl -I https://igwe.org/.env
curl -I https://igwe.org/.git/config
curl -I https://igwe.org/wp-login.php
curl -I https://igwe.org/xmlrpc.php
```

Expected result: `404`.

## Launch status

When all checks pass, PlazaPanel is considered:

```text
PlazaPanel 0.1.0 MVP RC23
Launch-ready for Chidi’s own managed hosting use
```
