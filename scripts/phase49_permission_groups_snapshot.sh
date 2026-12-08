#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"

cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py shell -c "
from django.contrib.auth.models import Group, User
print('Groups:')
for g in Group.objects.order_by('name'):
    print('-', g.name, 'users=', g.user_set.count())
print('Users:')
for u in User.objects.order_by('username'):
    print('-', u.username, 'staff=', u.is_staff, 'superuser=', u.is_superuser, 'groups=', list(u.groups.values_list('name', flat=True)))
"
