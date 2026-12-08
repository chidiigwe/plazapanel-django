#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"
source env/bin/activate
python manage.py plazapanel_version
python manage.py check
python manage.py migrate --plan
python manage.py phase39_launch_audit --strict
python manage.py phase40_product_structure_audit --strict
python manage.py test backups websites databases sslmanager tasklog -v 2
python manage.py collectstatic --noinput
systemctl status plazapanel --no-pager
