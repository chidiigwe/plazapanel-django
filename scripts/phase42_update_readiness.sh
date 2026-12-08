#!/usr/bin/env bash
set -euo pipefail
APP_DIR="${1:-/opt/plazapanel/plazapanel_phase1}"
cd "$APP_DIR"
source env/bin/activate
python manage.py plazapanel_version
python manage.py phase42_update_audit --strict
python manage.py check
systemctl status plazapanel --no-pager
