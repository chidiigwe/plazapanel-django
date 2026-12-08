#!/usr/bin/env bash
set -euo pipefail

# PlazaPanel Phase 30 Installer v2
# Target: Ubuntu 24.04 LTS VPS or LXD container.
# Typical local-source install:
#   sudo PANEL_DOMAIN=panel.example.com ADMIN_EMAIL=you@example.com bash scripts/install_plazapanel.sh --local /path/to/plazapanel_source
# Existing live test install should normally use scripts/update_plazapanel.sh instead of this installer.

APP_USER="${APP_USER:-plazapanel}"
APP_GROUP="${APP_GROUP:-plazapanel}"
APP_DIR="${APP_DIR:-/opt/plazapanel}"
PROJECT_DIR="${PROJECT_DIR:-$APP_DIR/app}"
VENV_DIR="${VENV_DIR:-$APP_DIR/env}"
PANEL_DOMAIN="${PANEL_DOMAIN:-}"
ADMIN_EMAIL="${ADMIN_EMAIL:-admin@example.com}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
PHP_VERSION="${PHP_VERSION:-8.3}"
PUBLIC_IP="${PUBLIC_IP:-}"
CONTAINER_IP="${CONTAINER_IP:-}"
LOCAL_SOURCE=""
GIT_REPO_URL="${GIT_REPO_URL:-}"
BIND_ADDRESS="${BIND_ADDRESS:-127.0.0.1:8001}"
WORKERS="${WORKERS:-3}"

PROVISIONING_ENABLED="${PROVISIONING_ENABLED:-False}"
DB_PROVISIONING_ENABLED="${DB_PROVISIONING_ENABLED:-False}"
SSL_PROVISIONING_ENABLED="${SSL_PROVISIONING_ENABLED:-False}"
BACKUP_PROVISIONING_ENABLED="${BACKUP_PROVISIONING_ENABLED:-True}"
CERTBOT_STAGING="${CERTBOT_STAGING:-True}"
PLAZAPANEL_ADMIN_URL="${PLAZAPANEL_ADMIN_URL:-plazapanel-admin/}"
CREATE_DB_ADMIN="${CREATE_DB_ADMIN:-True}"
DB_ADMIN_USER="${DB_ADMIN_USER:-plazapanel_admin}"
DB_ADMIN_PASSWORD="${DB_ADMIN_PASSWORD:-}"

if [[ "${1:-}" == "--local" ]]; then
  LOCAL_SOURCE="${2:-}"
fi

require_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    echo "Run as root/sudo."
    exit 1
  fi
}

require_domain() {
  if [[ -z "$PANEL_DOMAIN" ]]; then
    echo "PANEL_DOMAIN is required, e.g. PANEL_DOMAIN=panel.example.com"
    exit 1
  fi
}

make_secret() { $PYTHON_BIN - <<'PY'
import secrets
print(secrets.token_urlsafe(64))
PY
}

make_password() { $PYTHON_BIN - <<'PY'
import secrets
print(secrets.token_urlsafe(24))
PY
}

apt_install() {
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y \
    python3 python3-venv python3-pip python3-dev build-essential \
    nginx mariadb-server mariadb-client \
    php${PHP_VERSION}-fpm php${PHP_VERSION}-mysql php${PHP_VERSION}-curl php${PHP_VERSION}-mbstring \
    php${PHP_VERSION}-xml php${PHP_VERSION}-zip php${PHP_VERSION}-gd php${PHP_VERSION}-intl php${PHP_VERSION}-opcache \
    composer certbot python3-certbot-nginx git curl rsync unzip tar ufw openssl ca-certificates nano
  systemctl enable --now nginx mariadb php${PHP_VERSION}-fpm
}

create_user_and_dirs() {
  if ! getent group "$APP_GROUP" >/dev/null; then
    groupadd --system "$APP_GROUP"
  fi
  if ! id "$APP_USER" >/dev/null 2>&1; then
    useradd --system --create-home --home-dir "$APP_DIR" --shell /bin/bash --gid "$APP_GROUP" "$APP_USER"
  fi
  mkdir -p "$APP_DIR" "$PROJECT_DIR" /var/log/plazapanel /var/backups/plazapanel /var/www/plazapanel
  chown -R "$APP_USER:$APP_GROUP" "$APP_DIR" /var/log/plazapanel
  # /var/www/plazapanel and /var/backups/plazapanel may be root-managed during provisioning.
}

install_source() {
  if [[ -n "$LOCAL_SOURCE" ]]; then
    rsync -a --delete \
      --exclude 'env/' --exclude '.git/' --exclude 'db.sqlite3' --exclude '.env' --exclude 'media/' --exclude 'staticfiles/' --exclude 'plazapanel_phase20/' \
      "$LOCAL_SOURCE"/ "$PROJECT_DIR"/
  elif [[ -n "$GIT_REPO_URL" ]]; then
    rm -rf "$PROJECT_DIR"
    git clone "$GIT_REPO_URL" "$PROJECT_DIR"
  else
    echo "Provide --local /path/to/source or GIT_REPO_URL."
    exit 1
  fi
  chown -R "$APP_USER:$APP_GROUP" "$PROJECT_DIR"
}

configure_db_admin() {
  if [[ "$CREATE_DB_ADMIN" == "True" || "$CREATE_DB_ADMIN" == "true" ]]; then
    if [[ -z "$DB_ADMIN_PASSWORD" ]]; then DB_ADMIN_PASSWORD="$(make_password)"; fi
    mysql <<SQL
CREATE USER IF NOT EXISTS '${DB_ADMIN_USER}'@'localhost' IDENTIFIED BY '${DB_ADMIN_PASSWORD}';
GRANT ALL PRIVILEGES ON *.* TO '${DB_ADMIN_USER}'@'localhost' WITH GRANT OPTION;
FLUSH PRIVILEGES;
SQL
  fi
}

create_env() {
  local secret; secret="$(make_secret)"
  cat > "$PROJECT_DIR/.env" <<ENV
DEBUG=False
SECRET_KEY=$secret
ALLOWED_HOSTS=$PANEL_DOMAIN,127.0.0.1,localhost
CSRF_TRUSTED_ORIGINS=https://$PANEL_DOMAIN
PLAZAPANEL_ADMIN_URL=$PLAZAPANEL_ADMIN_URL

PLAZAPANEL_PROVISIONING_ENABLED=$PROVISIONING_ENABLED
PLAZAPANEL_DB_PROVISIONING_ENABLED=$DB_PROVISIONING_ENABLED
PLAZAPANEL_SSL_PROVISIONING_ENABLED=$SSL_PROVISIONING_ENABLED
PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=$BACKUP_PROVISIONING_ENABLED
PLAZAPANEL_COMMAND_DRY_RUN=False

PLAZAPANEL_WEB_ROOT=/var/www/plazapanel
PLAZAPANEL_BACKUP_ROOT=/var/backups/plazapanel
PLAZAPANEL_PUBLIC_IP=$PUBLIC_IP
PLAZAPANEL_CONTAINER_IP=$CONTAINER_IP
PLAZAPANEL_DNS_PANEL_DOMAIN=$PANEL_DOMAIN

PLAZAPANEL_MARIADB_ADMIN_USER=$DB_ADMIN_USER
PLAZAPANEL_MARIADB_ADMIN_PASSWORD=$DB_ADMIN_PASSWORD
PLAZAPANEL_MARIADB_HOST=localhost
PLAZAPANEL_MARIADB_PORT=3306
PLAZAPANEL_CERTBOT_EMAIL=$ADMIN_EMAIL
PLAZAPANEL_CERTBOT_STAGING=$CERTBOT_STAGING
PLAZAPANEL_CERTBOT_INCLUDE_WWW=True

SECURE_SSL_REDIRECT=True
SESSION_COOKIE_SECURE=True
CSRF_COOKIE_SECURE=True
SECURE_HSTS_SECONDS=31536000
SECURE_CONTENT_TYPE_NOSNIFF=True
X_FRAME_OPTIONS=DENY
SESSION_COOKIE_SAMESITE=Lax
CSRF_COOKIE_SAMESITE=Lax
LOG_LEVEL=INFO
ENV
  chmod 600 "$PROJECT_DIR/.env"
  chown "$APP_USER:$APP_GROUP" "$PROJECT_DIR/.env"
}

install_python_deps() {
  sudo -u "$APP_USER" $PYTHON_BIN -m venv "$VENV_DIR"
  sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install --upgrade pip wheel
  sudo -u "$APP_USER" "$VENV_DIR/bin/pip" install -r "$PROJECT_DIR/requirements.txt"
}

run_django_setup() {
  cd "$PROJECT_DIR"
  sudo -u "$APP_USER" "$VENV_DIR/bin/python" manage.py migrate --noinput
  sudo -u "$APP_USER" "$VENV_DIR/bin/python" manage.py collectstatic --noinput || true
  sudo -u "$APP_USER" "$VENV_DIR/bin/python" manage.py check
  sudo -u "$APP_USER" "$VENV_DIR/bin/python" manage.py plazapanel_version
}

write_service() {
  PROJECT_DIR="$PROJECT_DIR" VENV_DIR="$VENV_DIR" APP_USER="$APP_USER" APP_GROUP="$APP_GROUP" BIND_ADDRESS="$BIND_ADDRESS" \
    bash "$PROJECT_DIR/scripts/configure_plazapanel_service.sh"
}

write_nginx() {
  cat > /etc/nginx/sites-available/plazapanel <<NGINX
server {
    listen 80;
    server_name $PANEL_DOMAIN;
    client_max_body_size 100M;

    location /static/ { alias $PROJECT_DIR/staticfiles/; }
    location /media/ { alias $PROJECT_DIR/media/; }

    location ~* /(\.env|db\.sqlite3|\.git|backups?|private) { deny all; return 404; }

    location / {
        proxy_pass http://$BIND_ADDRESS;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header X-Forwarded-Host \$host;
        proxy_redirect off;
    }
}
NGINX
  ln -sfn /etc/nginx/sites-available/plazapanel /etc/nginx/sites-enabled/plazapanel
  nginx -t
  systemctl reload nginx
}

print_done() {
  cat <<MSG

PlazaPanel Installer v2 completed.
Panel domain: https://$PANEL_DOMAIN
Project dir: $PROJECT_DIR
Service: systemctl status plazapanel
Logs: journalctl -u plazapanel -f

Create admin user:
  cd $PROJECT_DIR
  sudo -u $APP_USER $VENV_DIR/bin/python manage.py createsuperuser

Run release check:
  sudo PROJECT_DIR=$PROJECT_DIR bash $PROJECT_DIR/scripts/release_check.sh
MSG
}

main() {
  require_root
  require_domain
  apt_install
  create_user_and_dirs
  install_source
  configure_db_admin
  create_env
  install_python_deps
  run_django_setup
  write_service
  write_nginx
  print_done
}

main "$@"
