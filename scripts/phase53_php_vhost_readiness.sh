#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py phase53_php_vhost_audit --strict
