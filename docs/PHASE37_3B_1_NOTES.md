# Phase 37.3B.1 — Django Executor: Create Linux User + App Directories

This first executor phase only checks/creates the Linux user, creates the app directories, and sets ownership.

Dry run:

```bash
python manage.py phase37_3b1_account_dirs --domain testdjango.websiteplaza.net
```

Generate a host script:

```bash
python manage.py phase37_3b1_account_dirs --domain testdjango.websiteplaza.net --write-host-script /root/phase37_3b1_testdjango.sh
```

Run the generated script on the host server if LXD control is unavailable inside the PlazaPanel container.

Execute directly only if `lxc` is available in the current environment:

```bash
python manage.py phase37_3b1_account_dirs --domain testdjango.websiteplaza.net --execute --verbose-output
```
