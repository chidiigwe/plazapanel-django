#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/opt/plazapanel/plazapanel_phase1"

echo "============================================================"
echo "PlazaPanel Phase 35 HTTPS hardening installer"
echo "Expected project: $PROJECT_DIR"
echo "============================================================"

if [ ! -f "$PROJECT_DIR/manage.py" ]; then
  echo "ERROR: manage.py not found at $PROJECT_DIR"
  exit 1
fi

cd "$PROJECT_DIR"

if [ -d env ]; then
  source env/bin/activate
elif [ -d venv ]; then
  source venv/bin/activate
else
  echo "ERROR: No env/ or venv/ found."
  exit 1
fi

STAMP="$(date +%Y%m%d-%H%M%S)"

echo "=== 1. Creating backups ==="
cp .env "/root/plazapanel-env-before-phase35-$STAMP.bak"
cp core/settings.py "/root/plazapanel-settings-before-phase35-$STAMP.bak"
cp db.sqlite3 "/root/plazapanel-db-before-phase35-$STAMP.sqlite3"
tar -czf "/root/plazapanel-phase35-before-$STAMP.tar.gz" -C /opt/plazapanel plazapanel_phase1

echo "=== 2. Current PlazaPanel status ==="
python manage.py plazapanel_version || true
python manage.py plazapanel_check || true

echo ""
echo "Enter the public domain for the PlazaPanel interface."
echo "Examples: panel.websiteplaza.net, igwe.org, plaza.websiteplaza.net"
read -rp "PlazaPanel public domain: " PLAZAPANEL_DOMAIN

if [ -z "$PLAZAPANEL_DOMAIN" ]; then
  echo "ERROR: domain cannot be empty."
  exit 1
fi

echo ""
echo "Do you want the script to attempt Certbot certificate issuance/installation now?"
echo "Use yes only if this domain's DNS already points to this container/host path."
read -rp "Attempt Certbot now? [y/N]: " TRY_CERTBOT
TRY_CERTBOT="${TRY_CERTBOT:-N}"

echo ""
echo "Do you want to enable strict Django HTTPS hardening now?"
echo "This sets SECURE_SSL_REDIRECT=True, SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True."
echo "Only choose yes after HTTPS is confirmed working for the public domain."
read -rp "Enable strict HTTPS hardening now? [y/N]: " ENABLE_HARDENING
ENABLE_HARDENING="${ENABLE_HARDENING:-N}"

echo "=== 3. Ensure WhiteNoise remains installed ==="
python - <<'PY'
import importlib.util, subprocess, sys
if importlib.util.find_spec("whitenoise") is None:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "whitenoise"])
else:
    print("WhiteNoise already installed.")
PY

if ! grep -q "whitenoise" requirements.txt; then
  echo "whitenoise>=6.6" >> requirements.txt
fi

echo "=== 4. Patch .env for domain and HTTPS settings ==="
python scripts/phase35_patch_env.py "$PLAZAPANEL_DOMAIN" "$ENABLE_HARDENING"

echo "=== 5. Patch settings.py for proxy HTTPS awareness and Phase 35 version ==="
python scripts/phase35_patch_settings.py

echo "=== 6. Collect static ==="
python manage.py collectstatic --noinput

echo "=== 7. Optional Certbot step ==="
if [[ "$TRY_CERTBOT" =~ ^[Yy]$ ]]; then
  bash scripts/phase35_certbot_helper.sh "$PLAZAPANEL_DOMAIN"
else
  echo "Skipped Certbot attempt."
fi

echo "=== 8. Restart PlazaPanel ==="
systemctl restart plazapanel
sleep 3

echo "=== 9. Checks ==="
python manage.py check
python manage.py plazapanel_version
python manage.py plazapanel_check
curl -I "http://127.0.0.1:8000/static/css/plazapanel.css" || true

echo "============================================================"
echo "Phase 35 installer finished."
echo "Public domain configured: $PLAZAPANEL_DOMAIN"
echo ""
echo "If strict hardening is still off, confirm HTTPS in the browser first,"
echo "then run:"
echo "  bash scripts/phase35_enable_https_hardening.sh"
echo "============================================================"
