# PlazaPanel Phase 4 — Read-Only Server Dashboard

Phase 4 adds real read-only server health metrics.

## Added

- Hostname detection
- Primary local server IP detection
- OS version detection
- Kernel and architecture display
- CPU usage
- RAM usage
- Disk usage
- Uptime
- Load average where available
- Read-only service status checks for:
  - Nginx
  - Apache
  - MariaDB/MySQL
  - PHP-FPM
- Server dashboard progress cards
- Dashboard homepage metrics
- Server service helper layer in `server/services.py`
- Basic tests for server metrics

## Safety boundary

This phase does **not** run provisioning commands.

It does not:

- create websites
- create folders
- write Nginx/Apache configs
- reload services
- create databases
- run Certbot
- create backups
- delete anything

The only subprocess call is a whitelisted read-only `systemctl is-active <unit>` status check.

## Your local workflow

Since your project is already in:

```bash
/home/Django/plazapanel_phase1
```

and your zip downloads are in:

```bash
~/Downloads
```

use this pattern:

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

# Copy/update the files from the unzipped Phase 4 package into your project.
# Then run:
pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server
python manage.py runserver
```

You do **not** need to run `createsuperuser` again if your database already has your admin user.

## Next phase

Phase 5 should build the `ServerTask` task log system. That must come before real server provisioning.
