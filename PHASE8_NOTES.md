# PlazaPanel Phase 8 — Database Manager Data/UI Layer

Phase 8 adds the Database Manager foundation. It is still safe: it creates Django records, generated credentials, assignments to website records, and task-log entries only. It does **not** create real MariaDB databases or users yet.

## Added

- `DatabaseAccount` model
- Database admin registration
- Database forms
- Database list page with search/filtering
- Database create page
- Database detail page
- Database edit page
- Database delete confirmation page
- Generated database names and usernames
- Generated database passwords
- Optional assignment to a `Website`
- Dashboard database counts
- Task-log entries for database record actions
- Tests for database model, forms, and views

## Safety boundary

Phase 8 does not run:

- `CREATE DATABASE`
- `CREATE USER`
- `GRANT PRIVILEGES`
- `DROP DATABASE`
- `DROP USER`
- Any raw SQL command

Real MariaDB provisioning begins in Phase 9 through approved server actions only.

## New URL routes

```text
/databases/
/databases/create/
/databases/<id>/
/databases/<id>/edit/
/databases/<id>/delete/
```

## Normal update command

From your existing project directory:

```bash
cd /home/Django/plazapanel_phase1
source env/bin/activate

cp -r ~/Downloads/plazapanel_phase8/* .

pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test accounts server tasklog websites databases
python manage.py runserver
```

Do not run `createsuperuser` again.

## Next phase

Phase 9 should add real MariaDB provisioning through the safe action layer:

- create real MariaDB database
- create real MariaDB user
- grant privileges
- delete/drop through controlled actions
- record every command in Task Logs
