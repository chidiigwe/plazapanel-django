# Merge notes — one PlazaPanel codebase (Dec 8, 2026)

## The two lines

| | Live line | Test line |
|---|---|---|
| Container | `plazapanel` (igwe.org) | `plazapanel-test` (admin.websiteplaza.net) |
| Last activity | May 29, 2026 | Oct 27, 2026 |
| Role in history | Reached a working, provisioning panel first | Launched to prove the fresh-install experience for a third party |
| Serving posture | gunicorn as root, 0.0.0.0:8000 | gunicorn as `plazapanel` user, 127.0.0.1:8000 behind nginx |

Per Chidi (Dec 8, 2026): the test line is the product's future — its
posture and install assumptions are canonical. The live line's value is
its proven production record (sites, WordPress, databases, backups).

## What the diff actually showed

The lines share an identical source base. Across 212 shared Python
files, exactly four differed in content, and every difference was the
test line being ahead:

- `core/settings.py` — test line registers `djangoapps` + `releaseops`
  and adds `PLAZAPANEL_DJANGO_QUEUE`.
- `core/urls.py` — test line routes `django-apps/`.
- `websites/views.py` — test line redirects Django-runtime sites to the
  deployment manager (provision / regenerate / deploy / deploy_zip).
- `templates/websites/detail.html` — test line adds the
  "Deploy Django App" action.

Only in the test line: the `djangoapps` app (deployment pipeline),
the `releaseops` app, `templates/djangoapps/`, `scripts/make_release.sh`.

Only in the live line: one genuine shared-code improvement, taken by
this merge —

- `releasecheck/checks.py` — the live line's `first_public_domain()`
  (later the same day the lines split) also ignores `0.0.0.0` and plain
  IP addresses when picking a public domain for SSL checks.

Everything else unique to the live tree was runtime state, not source:
the venv, `db.sqlite3`, collected `staticfiles/`, `templates.fixed/`
(a partial template snapshot), and UI backup directories under
`backups/`. None of it was imported. `config/branding.json` differs
only in instance identity (igwe.org vs websiteplaza.net) — the test
line's neutral values are canonical in the repo; each deployment keeps
its own.

## Git history

- `0a71b91` — Import plazapanel-test line (Oct 2026) as canonical base
- `7b3b616` — Import plazapanel live line (May 2026, igwe.org) [branch `live-line-may2026`]
- merge commit — reconciles the two as analysed above

## Operational lesson recorded the same day

During this merge, root-run git operations left project directories
owned by root; the panel's SQLite database then refused writes from
the web process ("attempt to write a readonly database") and logins
broke. Ownership of the tree belongs to the `plazapanel` user: run
git and management commands as that user (or restore ownership
afterwards). See the Dec 8, 2026 incident note in the test-drive
report.
