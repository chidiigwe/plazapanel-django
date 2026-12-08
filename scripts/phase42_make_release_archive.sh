#!/usr/bin/env bash
set -euo pipefail
APP_DIR="${1:-/opt/plazapanel/plazapanel_phase1}"
OUT_DIR="${2:-/opt/plazapanel/releases}"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT_DIR"
cd "$APP_DIR"
tar \
  --exclude='./env' \
  --exclude='./staticfiles' \
  --exclude='./media' \
  --exclude='./db.sqlite3' \
  --exclude='./.env' \
  --exclude='./__pycache__' \
  --exclude='*.pyc' \
  -czf "$OUT_DIR/plazapanel-release-$STAMP.tar.gz" .
echo "$OUT_DIR/plazapanel-release-$STAMP.tar.gz"
