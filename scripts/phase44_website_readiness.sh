#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"
source env/bin/activate
python manage.py phase44_website_provisioning_audit --strict
python manage.py check
nginx -t
systemctl status plazapanel --no-pager
