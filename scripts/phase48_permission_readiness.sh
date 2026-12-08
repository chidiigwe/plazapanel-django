#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"

cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py phase48_permission_audit --strict || true

echo
echo "Recommended follow-up checks:"
echo "  1. Review warnings about missing groups/client portal paths."
echo "  2. Decide whether clients can perform destructive actions."
echo "  3. Add tests for cross-client access restrictions before enabling client access."
