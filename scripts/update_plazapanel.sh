#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel Phase 30 production updater.
# Usage inside container/VPS:
#   bash scripts/update_plazapanel.sh /tmp/plazapanel_update/plazapanel_phase30

APP_USER="${APP_USER:-root}"
APP_GROUP="${APP_GROUP:-root}"
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
SOURCE_DIR="${1:-}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root inside the PlazaPanel server/container."
  exit 1
fi

if [[ -z "$SOURCE_DIR" || ! -d "$SOURCE_DIR" ]]; then
  echo "Usage: bash scripts/update_plazapanel.sh /path/to/new/source"
  exit 1
fi

mkdir -p /root/plazapanel-update-backups
backup="/root/plazapanel-update-backups/plazapanel-code-$(date +%Y%m%d-%H%M%S).tar.gz"
tar --exclude="$PROJECT_DIR/env" --exclude="$PROJECT_DIR/db.sqlite3" --exclude="$PROJECT_DIR/media" --exclude="$PROJECT_DIR/staticfiles" -czf "$backup" -C "$PROJECT_DIR" . || true
echo "Code backup saved: $backup"

rsync -a --delete \
  --exclude 'env/' \
  --exclude '.git/' \
  --exclude 'db.sqlite3' \
  --exclude '.env' \
  --exclude 'media/' \
  --exclude 'staticfiles/' \
  --exclude 'plazapanel_phase20/' \
  --exclude 'plazapanel_phase21/' \
  --exclude 'plazapanel_phase22/' \
  --exclude 'plazapanel_phase23/' \
  --exclude 'plazapanel_phase24/' \
  --exclude 'plazapanel_phase25/' \
  --exclude 'plazapanel_phase26/' \
  --exclude 'plazapanel_phase27/' \
  --exclude 'plazapanel_phase28/' \
  --exclude 'plazapanel_phase29/' \
  --exclude 'plazapanel_phase30/' \
  "$SOURCE_DIR"/ "$PROJECT_DIR"/

find "$PROJECT_DIR" -type d -name '__pycache__' -prune -exec rm -rf {} +
chown -R "$APP_USER:$APP_GROUP" "$PROJECT_DIR" || true
cd "$PROJECT_DIR"
"$VENV_DIR/bin/pip" install -r requirements.txt
"$VENV_DIR/bin/python" manage.py migrate --noinput
"$VENV_DIR/bin/python" manage.py check
"$VENV_DIR/bin/python" manage.py plazapanel_version
"$VENV_DIR/bin/python" manage.py plazapanel_check || true
python3 -m compileall -q "$PROJECT_DIR"

if systemctl list-unit-files | grep -q '^plazapanel.service'; then
  systemctl restart plazapanel
  systemctl status plazapanel --no-pager
else
  echo "plazapanel.service is not installed yet. Run: bash scripts/configure_plazapanel_service.sh"
fi
