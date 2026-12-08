#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="/opt/plazapanel/plazapanel_phase1"
BACKUP_DIR="/root/plazapanel-phase36-backups-$(date +%Y%m%d-%H%M%S)"

echo "============================================================"
echo "PlazaPanel Phase 36 UI/UX polish installer"
echo "Expected project: $PROJECT_DIR"
echo "============================================================"

if [ ! -f "$PROJECT_DIR/manage.py" ]; then
  echo "ERROR: manage.py not found at $PROJECT_DIR" >&2
  exit 1
fi

cd "$PROJECT_DIR"
mkdir -p "$BACKUP_DIR/templates/base" "$BACKUP_DIR/templates/dashboard" "$BACKUP_DIR/static/css"

cp templates/base/dashboard_base.html "$BACKUP_DIR/templates/base/dashboard_base.html"
cp templates/dashboard/home.html "$BACKUP_DIR/templates/dashboard/home.html"
cp static/css/plazapanel.css "$BACKUP_DIR/static/css/plazapanel.css"
cp core/version.py "$BACKUP_DIR/core-version.py" 2>/dev/null || true
cp db.sqlite3 "$BACKUP_DIR/db.sqlite3" 2>/dev/null || true

echo "Backups saved to: $BACKUP_DIR"

echo "Installing polished UI templates and CSS..."
cp /root/plazapanel_phase36_ui_polish/templates/base/dashboard_base.html templates/base/dashboard_base.html
cp /root/plazapanel_phase36_ui_polish/templates/dashboard/home.html templates/dashboard/home.html
cp /root/plazapanel_phase36_ui_polish/static/css/plazapanel.css static/css/plazapanel.css

if [ -f env/bin/activate ]; then
  source env/bin/activate
fi

echo "Updating version label to Phase 36..."
python - <<'PY'
from pathlib import Path
p = Path("core/version.py")
if p.exists():
    text = p.read_text()
    replacements = {
        "0.1.0-mvp-rc19": "0.1.0-mvp-rc20",
        "Phase 35": "Phase 36",
        "HTTPS, SSL Automation, and Public Domain Hardening": "Professional UI/UX Polish and Managed Hosting Workflow Cleanup",
        "Phase 35 · HTTPS, SSL Automation, and Public Domain Hardening": "Phase 36 · Professional UI/UX Polish and Managed Hosting Workflow Cleanup",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    p.write_text(text)
    print("Updated core/version.py")
PY

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Running Django checks..."
python manage.py check

echo "Restarting PlazaPanel..."
systemctl restart plazapanel
sleep 2

echo "Verifying PlazaPanel..."
python manage.py plazapanel_version
python manage.py plazapanel_check

echo "============================================================"
echo "Phase 36 UI polish installed. Hard-refresh browser with Ctrl+F5."
echo "Rollback backup: $BACKUP_DIR"
echo "============================================================"
