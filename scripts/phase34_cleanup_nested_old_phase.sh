#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-/opt/plazapanel/plazapanel_phase1}"
NESTED="${PROJECT_ROOT}/plazapanel_phase20"

if [ ! -d "$PROJECT_ROOT" ]; then
  echo "ERROR: Project root not found: $PROJECT_ROOT"
  exit 1
fi

if [ ! -d "$NESTED" ]; then
  echo "OK: No nested old phase folder found at $NESTED"
  exit 0
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="/root/plazapanel_phase20_old_nested_${STAMP}"

echo "Moving old nested folder:"
echo "  From: $NESTED"
echo "  To:   $DEST"

mv "$NESTED" "$DEST"

echo "OK: Moved nested old phase folder."
echo "Rollback command:"
echo "  mv '$DEST' '$NESTED'"
