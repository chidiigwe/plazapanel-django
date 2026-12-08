#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
echo "PlazaPanel Phase 40 structure snapshot"
echo "Generated: $(date -Is)"
echo
printf 'Project directory: %s\n' "$PROJECT_DIR"
printf 'Product root: /opt/plazapanel\n'
echo
find /opt/plazapanel -maxdepth 2 -type d | sort
echo
systemctl cat plazapanel || true
echo
cd "$PROJECT_DIR"
find . -maxdepth 2 -type d | sort
