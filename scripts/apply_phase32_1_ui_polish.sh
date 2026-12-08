#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"

python manage.py check
python manage.py plazapanel_version
echo "Phase 32.1 UI files applied. Restart plazapanel.service after syncing."
