#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/opt/plazapanel/plazapanel_phase1"
cd "$PROJECT_DIR"

if [ -d env ]; then
  source env/bin/activate
else
  source venv/bin/activate
fi

DOMAIN="$(grep '^PLAZAPANEL_PUBLIC_DOMAIN=' .env | cut -d= -f2- | tr -d '\r' || true)"

if [ -z "$DOMAIN" ]; then
  echo "ERROR: PLAZAPANEL_PUBLIC_DOMAIN not set in .env."
  echo "Run bash apply_phase35.sh first."
  exit 1
fi

echo "Checking HTTPS response for https://$DOMAIN ..."
if ! curl -k -I "https://$DOMAIN" >/tmp/plazapanel_phase35_https_check.txt 2>&1; then
  cat /tmp/plazapanel_phase35_https_check.txt
  echo "ERROR: HTTPS check failed. Not enabling strict hardening."
  exit 1
fi

cat /tmp/plazapanel_phase35_https_check.txt

cp .env "/root/plazapanel-env-before-enable-https-$(date +%Y%m%d-%H%M%S).bak"

python - <<'PY'
from pathlib import Path

p = Path(".env")
text = p.read_text()

updates = {
    "SECURE_SSL_REDIRECT": "True",
    "SESSION_COOKIE_SECURE": "True",
    "CSRF_COOKIE_SECURE": "True",
    "SECURE_HSTS_SECONDS": "31536000",
    "PLAZAPANEL_SSL_PROVISIONING_ENABLED": "True",
}

lines = text.splitlines()
seen = set()
new = []
for line in lines:
    if "=" in line and not line.strip().startswith("#"):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            new.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            new.append(line)
    else:
        new.append(line)

for key, value in updates.items():
    if key not in seen:
        new.append(f"{key}={value}")

p.write_text("\n".join(new) + "\n")
print("Enabled strict HTTPS hardening in .env.")
PY

systemctl restart plazapanel
sleep 3
python manage.py check --deploy
python manage.py plazapanel_check
