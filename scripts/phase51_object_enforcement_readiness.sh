#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"

cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py phase51_object_enforcement_audit --strict
