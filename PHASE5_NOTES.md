# PlazaPanel Phase 5 — Task Log System

Phase 5 adds the audit foundation required before real server automation begins.

## Added

- `ServerTask` model
- Task statuses: pending, running, success, failed, cancelled
- Task types for websites, databases, SSL, backups, services, and server checks
- Admin registration for task logs
- Task list page with search and filters
- Task detail page with command/action, output, error, timing, and user
- `tasklog/services.py` helper functions
- Tests for model, service helpers, and protected views
- Dashboard now shows task log counts and recent task activity

## Safety boundary

This phase does not run filesystem, Nginx/Apache, MariaDB, Certbot, backup, or service restart commands.
It only records audit tasks in the Django database.

Future phases should send all server actions through approved action names and record them as `ServerTask` objects.
Never execute arbitrary command text submitted from a browser.

## Install/update from your current working folder

Your working path:

```bash
/home/Django/plazapanel_phase1
```

Your downloads path:

```bash
~/Downloads
```

Update command:

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate
cp -r ~/Downloads/plazapanel_phase5/* .
pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog
python manage.py runserver
```

Do not run `createsuperuser` again if your `chidi` admin user already exists.
