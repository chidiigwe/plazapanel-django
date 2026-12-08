#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/opt/plazapanel/plazapanel_phase1"
TS="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="/root/plazapanel-phase37-backups-$TS"

echo "============================================================"
echo "PlazaPanel Phase 37 Website Provisioning Finalization"
echo "Expected project: $PROJECT_DIR"
echo "============================================================"

if [ "$(pwd)" != "$PROJECT_DIR" ]; then
  echo "ERROR: Run from $PROJECT_DIR"
  exit 1
fi

if [ ! -f "manage.py" ]; then
  echo "ERROR: manage.py not found."
  exit 1
fi

mkdir -p "$BACKUP_DIR"

echo "=== 1. Creating backups ==="
cp -a templates/websites "$BACKUP_DIR/templates_websites" 2>/dev/null || true
cp -a websites "$BACKUP_DIR/websites_app" 2>/dev/null || true
cp -a static/css/plazapanel.css "$BACKUP_DIR/plazapanel.css" 2>/dev/null || true
cp -a core/version.py "$BACKUP_DIR/version.py" 2>/dev/null || true
cp -a db.sqlite3 "$BACKUP_DIR/db.sqlite3" 2>/dev/null || true
cp -a .env "$BACKUP_DIR/env" 2>/dev/null || true

echo "=== 2. Installing Phase 37 files ==="
mkdir -p templates/websites
mkdir -p static/css
mkdir -p websites/management/commands
mkdir -p docs

cp -a /root/plazapanel_phase37_website_provisioning_finalization/templates/websites/detail.html templates/websites/detail.html
cp -a /root/plazapanel_phase37_website_provisioning_finalization/websites/management/commands/phase37_website_audit.py websites/management/commands/phase37_website_audit.py
cp -a /root/plazapanel_phase37_website_provisioning_finalization/docs/PHASE37_NOTES.md docs/PHASE37_NOTES.md

echo "=== 3. Appending Phase 37 CSS ==="
cat /root/plazapanel_phase37_website_provisioning_finalization/static/css/phase37.css >> static/css/plazapanel.css

echo "=== 4. Updating version label ==="
python scripts/phase37_patch_version.py

echo "=== 5. Collecting static files ==="
source env/bin/activate
python manage.py collectstatic --noinput

echo "=== 6. Running Django checks ==="
python manage.py check

echo "=== 7. Running website audit ==="
python manage.py phase37_website_audit || true

echo "=== 8. Restarting PlazaPanel ==="
systemctl restart plazapanel
sleep 2

echo "=== 9. Verifying PlazaPanel ==="
python manage.py plazapanel_version
python manage.py plazapanel_check

echo "============================================================"
echo "Phase 37 installed."
echo "Backups saved to: $BACKUP_DIR"
echo "Hard-refresh browser with Ctrl+F5."
echo "============================================================"
