#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="/root/plazapanel-phase45-database-snapshot-$STAMP.txt"

{
  echo "PlazaPanel Phase 45 Database Snapshot"
  echo "Generated: $STAMP"
  echo
  cd "$PROJECT_DIR"
  "$VENV_DIR/bin/python" manage.py plazapanel_version || true
  echo
  "$VENV_DIR/bin/python" manage.py phase45_database_manager_audit || true
  echo
  echo "MariaDB service:"
  systemctl status mariadb --no-pager || true
  echo
  echo "Database app files:"
  find databases templates/databases -maxdepth 3 -type f 2>/dev/null | sort || true
} | tee "$OUT"

echo "Snapshot saved to $OUT"
