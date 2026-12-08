#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
cd "$PROJECT_DIR"
source "$VENV_DIR/bin/activate"
python manage.py phase43_security_audit --strict
python manage.py check
