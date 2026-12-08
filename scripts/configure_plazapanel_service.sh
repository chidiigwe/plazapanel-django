#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
APP_USER="${APP_USER:-root}"
APP_GROUP="${APP_GROUP:-root}"
BIND_ADDRESS="${BIND_ADDRESS:-0.0.0.0:8000}"
WORKERS="${WORKERS:-3}"
TIMEOUT="${TIMEOUT:-120}"
LOG_DIR="${LOG_DIR:-/var/log/plazapanel}"
ACCESS_LOG="${ACCESS_LOG:-$LOG_DIR/access.log}"
ERROR_LOG="${ERROR_LOG:-$LOG_DIR/error.log}"
SERVICE_PATH="/etc/systemd/system/plazapanel.service"
TEMPLATE_PATH="${TEMPLATE_PATH:-$PROJECT_DIR/deploy/systemd/plazapanel.service.template}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root inside the PlazaPanel server/container."
  exit 1
fi

if [[ ! -d "$PROJECT_DIR" ]]; then
  echo "Project directory not found: $PROJECT_DIR"
  exit 1
fi

if [[ ! -x "$VENV_DIR/bin/gunicorn" ]]; then
  echo "Gunicorn not found at $VENV_DIR/bin/gunicorn. Activate the env and run: pip install -r requirements.txt"
  exit 1
fi

if [[ ! -f "$PROJECT_DIR/.env" ]]; then
  echo ".env not found at $PROJECT_DIR/.env"
  exit 1
fi

mkdir -p "$LOG_DIR"
touch "$ACCESS_LOG" "$ERROR_LOG"
chown -R "$APP_USER:$APP_GROUP" "$LOG_DIR" || true

if [[ -f "$SERVICE_PATH" ]]; then
  cp "$SERVICE_PATH" "$SERVICE_PATH.bak-$(date +%Y%m%d-%H%M%S)"
fi

python3 - <<PY
from pathlib import Path
replacements = {
    '{{APP_USER}}': '$APP_USER',
    '{{APP_GROUP}}': '$APP_GROUP',
    '{{PROJECT_DIR}}': '$PROJECT_DIR',
    '{{VENV_DIR}}': '$VENV_DIR',
    '{{BIND_ADDRESS}}': '$BIND_ADDRESS',
    '{{WORKERS}}': '$WORKERS',
    '{{TIMEOUT}}': '$TIMEOUT',
    '{{ACCESS_LOG}}': '$ACCESS_LOG',
    '{{ERROR_LOG}}': '$ERROR_LOG',
}
template = Path('$TEMPLATE_PATH').read_text(encoding='utf-8')
for key, value in replacements.items():
    template = template.replace(key, value)
Path('$SERVICE_PATH').write_text(template, encoding='utf-8')
PY

systemctl daemon-reload
systemctl enable --now plazapanel
systemctl status plazapanel --no-pager

echo ""
echo "PlazaPanel service configured."
echo "Use: systemctl restart plazapanel"
echo "Use: journalctl -u plazapanel -f"
