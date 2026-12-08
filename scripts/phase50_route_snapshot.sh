#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"

cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py shell -c "
from django.urls import get_resolver
names=[n for n in get_resolver().reverse_dict.keys() if isinstance(n,str)]
for n in sorted(names):
    if 'clientportal' in n or 'accounts' in n:
        print(n)
"
