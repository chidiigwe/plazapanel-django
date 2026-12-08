#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(pwd)"
EXPECTED="/opt/plazapanel/plazapanel_phase1"

echo "============================================================"
echo "PlazaPanel Phase 34 live hardening installer"
echo "Current directory: ${PROJECT_ROOT}"
echo "Expected live project: ${EXPECTED}"
echo "============================================================"

if [ ! -f "${PROJECT_ROOT}/manage.py" ]; then
  echo "ERROR: manage.py not found. Run this script from the PlazaPanel project root."
  echo "Expected:"
  echo "  cd /opt/plazapanel/plazapanel_phase1"
  echo "  bash apply_phase34.sh"
  exit 1
fi

if [ ! -d "${PROJECT_ROOT}/core" ]; then
  echo "ERROR: core/ directory not found. Wrong project directory."
  exit 1
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="/root/plazapanel_phase34_backups"
mkdir -p "$BACKUP_DIR"

echo "Creating full project backup..."
tar -czf "${BACKUP_DIR}/plazapanel_phase1_before_phase34_${STAMP}.tar.gz" -C /opt/plazapanel plazapanel_phase1

if [ -f "${PROJECT_ROOT}/db.sqlite3" ]; then
  echo "Creating database backup..."
  cp "${PROJECT_ROOT}/db.sqlite3" "${BACKUP_DIR}/db_before_phase34_${STAMP}.sqlite3"
fi

echo "Ensuring static folders exist..."
mkdir -p "${PROJECT_ROOT}/static/css" "${PROJECT_ROOT}/static/img" "${PROJECT_ROOT}/staticfiles" "${PROJECT_ROOT}/media"

echo "Installing Phase 34 static files..."
if [ -f "${PROJECT_ROOT}/static/css/plazapanel.css" ]; then
  cp "${PROJECT_ROOT}/static/css/plazapanel.css" "${PROJECT_ROOT}/static/css/plazapanel.css.bak-phase34-${STAMP}"
fi
cp "static/css/plazapanel.css" "${PROJECT_ROOT}/static/css/plazapanel.css"
cp "static/img/favicon.svg" "${PROJECT_ROOT}/static/img/favicon.svg"

echo "Installing Phase 34 env example..."
cp ".env.phase34.example" "${PROJECT_ROOT}/.env.phase34.example"

echo "Patching core/settings.py..."
python3 scripts/phase34_patch_settings.py

echo "Checking if .env has DEBUG=False..."
if [ -f "${PROJECT_ROOT}/.env" ]; then
  if grep -q "^DEBUG=" "${PROJECT_ROOT}/.env"; then
    sed -i 's/^DEBUG=.*/DEBUG=False/' "${PROJECT_ROOT}/.env"
  else
    echo "DEBUG=False" >> "${PROJECT_ROOT}/.env"
  fi

  if ! grep -q "^SECURE_SSL_REDIRECT=" "${PROJECT_ROOT}/.env"; then
    echo "SECURE_SSL_REDIRECT=False" >> "${PROJECT_ROOT}/.env"
  fi
  if ! grep -q "^SESSION_COOKIE_SECURE=" "${PROJECT_ROOT}/.env"; then
    echo "SESSION_COOKIE_SECURE=False" >> "${PROJECT_ROOT}/.env"
  fi
  if ! grep -q "^CSRF_COOKIE_SECURE=" "${PROJECT_ROOT}/.env"; then
    echo "CSRF_COOKIE_SECURE=False" >> "${PROJECT_ROOT}/.env"
  fi
  if ! grep -q "^SECURE_HSTS_SECONDS=" "${PROJECT_ROOT}/.env"; then
    echo "SECURE_HSTS_SECONDS=0" >> "${PROJECT_ROOT}/.env"
  fi
  if ! grep -q "^SECURE_PROXY_SSL_HEADER=" "${PROJECT_ROOT}/.env"; then
    echo "SECURE_PROXY_SSL_HEADER=True" >> "${PROJECT_ROOT}/.env"
  fi
else
  echo "WARNING: .env not found. Creating a minimal .env from .env.phase34.example."
  cp "${PROJECT_ROOT}/.env.phase34.example" "${PROJECT_ROOT}/.env"
fi

echo "Activating virtual environment..."
if [ -f "${PROJECT_ROOT}/env/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "${PROJECT_ROOT}/env/bin/activate"
elif [ -f "${PROJECT_ROOT}/venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "${PROJECT_ROOT}/venv/bin/activate"
else
  echo "ERROR: Could not find env/ or venv/."
  exit 1
fi

echo "Running Django checks before collectstatic..."
python manage.py check

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Restarting PlazaPanel service..."
systemctl restart plazapanel

echo "Waiting briefly for service..."
sleep 2

echo "Service status:"
systemctl status plazapanel --no-pager || true

echo "Running PlazaPanel version/check..."
python manage.py plazapanel_version || true
python manage.py plazapanel_check || true

echo "Running deploy check..."
python manage.py check --deploy || true

echo "============================================================"
echo "Phase 34 applied."
echo ""
echo "Backups are in:"
echo "  ${BACKUP_DIR}"
echo ""
echo "IMPORTANT:"
echo "  If the site is currently accessed by HTTP only, leave:"
echo "    SECURE_SSL_REDIRECT=False"
echo "    SESSION_COOKIE_SECURE=False"
echo "    CSRF_COOKIE_SECURE=False"
echo "    SECURE_HSTS_SECONDS=0"
echo ""
echo "  Only turn those on after HTTPS is confirmed through Nginx."
echo "============================================================"
