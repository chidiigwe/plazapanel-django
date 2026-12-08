# PlazaPanel Phase 17 Notes — Production Hardening

## Added

- Production security settings controlled by `.env`
- Configurable Django admin URL with `PLAZAPANEL_ADMIN_URL`
- HTTPS/security-cookie defaults when `DEBUG=False`
- HSTS, referrer policy, content-type nosniff, proxy SSL settings
- Protected-path guidance for `.env`, SQLite database, backups, and private files
- Nginx production template with HTTPS server block and private-file denies
- Updated production environment template
- Stronger `plazapanel_check --strict` command
- Security hardening documentation
- Phase 17 tests for hardening checks

## Important

The default local development setup still works with:

```env
DEBUG=True
PLAZAPANEL_ADMIN_URL=admin/
```

On a real VPS, use a private admin route, for example:

```env
PLAZAPANEL_ADMIN_URL=plazapanel-admin-7d92/
```

## Local update command

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

cp -r ~/Downloads/plazapanel_phase17/* .

pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog websites databases sslmanager backups
python manage.py plazapanel_check
python manage.py runserver
```

Do not run `createsuperuser` again.

## Production check

On a production VPS after configuring `.env`:

```bash
python manage.py plazapanel_check --strict
```

Strict mode should pass before you consider the panel production-ready.
