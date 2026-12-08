# PlazaPanel Release Checklist

## 1. Environment and health

- [ ] `python manage.py check` returns no issues.
- [ ] `python manage.py plazapanel_release_readiness` returns 100%.
- [ ] `DEBUG=False`.
- [ ] `ALLOWED_HOSTS` contains the production domain.
- [ ] `CSRF_TRUSTED_ORIGINS` contains the production HTTPS origin.
- [ ] Login works.
- [ ] Branding page works.
- [ ] Release Readiness page works.

## 2. UI and product polish

- [ ] Sidebar links work.
- [ ] Branding is visible and correct.
- [ ] No visible development phase notes appear in templates.
- [ ] Login input fields are readable.
- [ ] Product version and stage are correct.

## 3. Installer and packaging

- [ ] `installer/install_plazapanel.sh` exists.
- [ ] Installer writes `DEBUG`, `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS`.
- [ ] Installer fixes SQLite ownership after migrations.
- [ ] `scripts/make_release.sh` exists and is executable.
- [ ] Release archive builds successfully.

## 4. Archive safety

Confirm the archive excludes `.env`, `db.sqlite3`, `env/`, `staticfiles/`, `media/*`, `backups/`, `logs/`, `.git/`, `__pycache__/`, and `*.bak`.

## 5. Fresh install test

- [ ] Create a fresh LXD container.
- [ ] Copy release archive into container.
- [ ] Extract release archive.
- [ ] Run installer.
- [ ] Run migrations.
- [ ] Create superuser.
- [ ] Confirm login.
- [ ] Confirm Release Readiness.
- [ ] Confirm Branding page.
- [ ] Confirm Nginx/Gunicorn route works.
- [ ] Confirm HTTPS through host proxy.

## 6. Promotion

- [ ] Apply release to test container first.
- [ ] Verify test container.
- [ ] Promote to original/stable container.
- [ ] Keep previous archive for rollback.
