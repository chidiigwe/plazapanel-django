#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"
source env/bin/activate
python manage.py migrate
python manage.py check
python manage.py plazapanel_version
python manage.py plazapanel_check
python manage.py plazapanel_service_status || true
systemctl status plazapanel --no-pager || true
nginx -t || true
systemctl status nginx --no-pager || true
systemctl status mariadb --no-pager || true
systemctl status php8.3-fpm --no-pager || true
