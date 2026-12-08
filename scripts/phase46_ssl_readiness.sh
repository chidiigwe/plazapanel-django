#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"

cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py phase46_ssl_manager_audit --strict
"$VENV_DIR/bin/python" manage.py check
nginx -t
systemctl is-active nginx
systemctl is-active plazapanel
