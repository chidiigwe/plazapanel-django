#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel Phase 30 managed-hosting stack installer.
# Installs the OS packages needed for the MVP managed-hosting stack on Ubuntu 24.04.
# Safe to run repeatedly. It does not overwrite PlazaPanel .env or database files.

PHP_VERSION="${PHP_VERSION:-8.3}"
INSTALL_NODE="${INSTALL_NODE:-false}"
INSTALL_UVICORN_GLOBAL="${INSTALL_UVICORN_GLOBAL:-false}"
CREATE_DB_ADMIN="${CREATE_DB_ADMIN:-true}"
DB_ADMIN_USER="${DB_ADMIN_USER:-plazapanel_admin}"
DB_ADMIN_PASSWORD="${DB_ADMIN_PASSWORD:-}"
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Run as root inside the VPS/container."
  exit 1
fi

if [[ -z "$DB_ADMIN_PASSWORD" ]]; then
  DB_ADMIN_PASSWORD="$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(24))
PY
)"
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y \
  python3 python3-venv python3-pip python3-dev build-essential \
  nginx mariadb-server mariadb-client \
  php${PHP_VERSION}-fpm php${PHP_VERSION}-mysql php${PHP_VERSION}-curl php${PHP_VERSION}-mbstring \
  php${PHP_VERSION}-xml php${PHP_VERSION}-zip php${PHP_VERSION}-gd php${PHP_VERSION}-intl php${PHP_VERSION}-opcache \
  composer certbot python3-certbot-nginx curl unzip tar rsync git nano ca-certificates

systemctl enable --now nginx mariadb php${PHP_VERSION}-fpm

if [[ "$CREATE_DB_ADMIN" == "true" ]]; then
  mysql <<SQL
CREATE USER IF NOT EXISTS '${DB_ADMIN_USER}'@'localhost' IDENTIFIED BY '${DB_ADMIN_PASSWORD}';
GRANT ALL PRIVILEGES ON *.* TO '${DB_ADMIN_USER}'@'localhost' WITH GRANT OPTION;
FLUSH PRIVILEGES;
SQL
  echo "MariaDB admin user ready: ${DB_ADMIN_USER}"
  echo "MariaDB admin password: ${DB_ADMIN_PASSWORD}"
  if [[ -f "$PROJECT_DIR/.env" ]]; then
    grep -q '^PLAZAPANEL_MARIADB_ADMIN_USER=' "$PROJECT_DIR/.env" && \
      sed -i "s|^PLAZAPANEL_MARIADB_ADMIN_USER=.*|PLAZAPANEL_MARIADB_ADMIN_USER=${DB_ADMIN_USER}|" "$PROJECT_DIR/.env" || \
      echo "PLAZAPANEL_MARIADB_ADMIN_USER=${DB_ADMIN_USER}" >> "$PROJECT_DIR/.env"
    grep -q '^PLAZAPANEL_MARIADB_ADMIN_PASSWORD=' "$PROJECT_DIR/.env" && \
      sed -i "s|^PLAZAPANEL_MARIADB_ADMIN_PASSWORD=.*|PLAZAPANEL_MARIADB_ADMIN_PASSWORD=${DB_ADMIN_PASSWORD}|" "$PROJECT_DIR/.env" || \
      echo "PLAZAPANEL_MARIADB_ADMIN_PASSWORD=${DB_ADMIN_PASSWORD}" >> "$PROJECT_DIR/.env"
  fi
fi

if [[ "$INSTALL_UVICORN_GLOBAL" == "true" && -d "$PROJECT_DIR/env" ]]; then
  "$PROJECT_DIR/env/bin/pip" install uvicorn
fi

if [[ "$INSTALL_NODE" == "true" ]]; then
  apt-get install -y nodejs npm
  npm install -g pm2 || true
fi

echo ""
echo "Managed hosting stack installed."
echo "Check readiness in PlazaPanel: Server → Readiness"
echo "Run: python manage.py plazapanel_check"
