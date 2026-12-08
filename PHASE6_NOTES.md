# PlazaPanel Phase 6 — Website Manager Data/UI Layer

Phase 6 adds the Website Manager foundation. It is still a safe phase: it creates and manages Django database records only. It does **not** create Linux users, folders, Nginx/Apache configs, PHP-FPM pools, SSL certificates, or databases on the server.

## Added

- `Website` model
- Website domain normalization and validation
- Safe document-root rule under `/var/www/plazapanel/`
- Website admin registration
- Website form
- Website list page with search/filtering
- Website create page
- Website detail page
- Website edit page
- Enable/disable website record action
- Suspend/unsuspend website record action
- Delete website record action
- Task-log entries for every website record action
- Dashboard website counts
- Tests for website model and views

## Safety boundary

This phase records actions such as:

- `phase6:create_website_record`
- `phase6:update_website_record`
- `phase6:toggle_website_active`
- `phase6:toggle_website_suspension`
- `phase6:delete_website_record`

These are audit actions only. Real provisioning comes in Phase 7.

## Install/update workflow

From your existing working project:

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

cp -r ~/Downloads/plazapanel_phase6/* .

pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog websites
python manage.py runserver
```

Do not run `createsuperuser` again. Use the existing user, or reset its password with:

```bash
python manage.py changepassword chidi
```

## Next phase

Phase 7 should add real website provisioning, through a safe command runner only:

- create website directories
- write Nginx config
- create default `index.html`
- test Nginx config
- reload Nginx
- log output/errors in `ServerTask`
