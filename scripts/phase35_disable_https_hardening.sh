#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/opt/plazapanel/plazapanel_phase1"
cd "$PROJECT_DIR"

if [ -d env ]; then
  source env/bin/activate
else
  source venv/bin/activate
fi

echo "This rollback only disables strict HTTPS settings in .env."
echo "It does not restore files from backups."

cp .env "/root/plazapanel-env-before-phase35-disable-https-$(date +%Y%m%d-%H%M%S).bak"

python - <<'PY'
from pathlib import Path
p = Path(".env")
text = p.read_text()
updates = {
    "SECURE_SSL_REDIRECT": "False",
    "SESSION_COOKIE_SECURE": "False",
    "CSRF_COOKIE_SECURE": "False",
    "SECURE_HSTS_SECONDS": "0",
}
lines = []
seen = set()
for line in text.splitlines():
    if "=" in line and not line.strip().startswith("#"):
        key = line.split("=", 1)[0].strip()
        if key in updates:
            lines.append(f"{key}={updates[key]}")
            seen.add(key)
        else:
            lines.append(line)
    else:
        lines.append(line)
for key, value in updates.items():
    if key not in seen:
        lines.append(f"{key}={value}")
p.write_text("\n".join(lines) + "\n")
print("Disabled strict HTTPS hardening.")
PY

systemctl restart plazapanel
python manage.py plazapanel_check
