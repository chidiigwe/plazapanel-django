# PlazaPanel Phase 7 — Safe Website Provisioning Layer

Phase 7 adds the first real server-provisioning layer for websites.

## What this phase adds

- Safe command runner in `server/command_runner.py`
- Real website provisioning service in `websites/provisioning.py`
- Website fields for provisioning status:
  - `is_provisioned`
  - `provisioned_at`
  - `nginx_config_path`
  - `nginx_enabled_path`
- Explicit **Provision on Server** action
- Enable/disable provisioned sites
- Suspend/unsuspend provisioned sites
- Remove Nginx config only
- Remove Nginx config and website files
- Full task-log recording for every server action
- Provisioning disabled by default for safety

## Important safety rule

Real provisioning is disabled by default:

```env
PLAZAPANEL_PROVISIONING_ENABLED=False
```

Keep it disabled on your main Ubuntu desktop.

Only enable it inside a safe LXD container or a test VPS:

```env
PLAZAPANEL_PROVISIONING_ENABLED=True
```

## Default provisioning paths

```env
PLAZAPANEL_WEB_ROOT=/var/www/plazapanel
PLAZAPANEL_NGINX_SITES_AVAILABLE=/etc/nginx/sites-available
PLAZAPANEL_NGINX_SITES_ENABLED=/etc/nginx/sites-enabled
```

A provisioned site uses this structure:

```text
/var/www/plazapanel/example.com/
├── public_html/
│   └── index.html
└── logs/
```

## Nginx behavior

When provisioning is enabled, PlazaPanel can:

1. Create the site directory.
2. Create a default `index.html`.
3. Write an Nginx virtual host config.
4. Create the symlink in `sites-enabled`.
5. Run `nginx -t`.
6. Reload Nginx.
7. Record success/failure in Task Logs.

## Approved commands only

The command runner only allows predefined actions:

```text
nginx_test   -> nginx -t
nginx_reload -> systemctl reload nginx
```

It does not allow arbitrary browser-submitted commands.

## Local development

After copying this phase into your working project:

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

cp -r ~/Downloads/plazapanel_phase7/* .

pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog websites
python manage.py runserver
```

Do not run `createsuperuser` again.

## Recommended real provisioning test

Use LXD:

```bash
lxc launch ubuntu:24.04 plazapanel-test
lxc exec plazapanel-test -- bash
```

Then install Nginx/Python/MariaDB and run PlazaPanel inside the container before trying a real VPS.
