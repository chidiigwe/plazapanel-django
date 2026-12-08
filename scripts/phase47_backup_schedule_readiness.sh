#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py phase47_backup_scheduling_audit --strict
"$VENV_DIR/bin/python" manage.py check
systemctl status plazapanel --no-pager
