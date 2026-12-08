#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"
for d in plazapanel_phase20 plazapanel_phase21 plazapanel_phase22 plazapanel_phase23 plazapanel_phase24 plazapanel_phase25 plazapanel_phase26 plazapanel_phase27 plazapanel_phase28 plazapanel_phase29 plazapanel_phase30; do
  if [[ -d "$d" ]]; then
    echo "Removing accidental nested source folder: $PROJECT_DIR/$d"
    rm -rf "$d"
  fi
done
find . -type d -name '__pycache__' -prune -exec rm -rf {} +
echo "Cleanup completed."
