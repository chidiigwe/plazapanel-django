#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="/opt/plazapanel/plazapanel_phase1"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="/root/plazapanel-phase36-1-backups-${STAMP}"

echo "============================================================"
echo "PlazaPanel Phase 36.1 internal pages UI polish"
echo "Project: ${PROJECT_DIR}"
echo "============================================================"

if [ ! -f "${PROJECT_DIR}/manage.py" ]; then
  echo "ERROR: manage.py not found at ${PROJECT_DIR}"
  exit 1
fi

cd "${PROJECT_DIR}"
mkdir -p "${BACKUP_DIR}"

echo "Creating backups..."
cp -a templates "${BACKUP_DIR}/templates"
cp -a static/css "${BACKUP_DIR}/css"
cp core/version.py "${BACKUP_DIR}/version.py" || true

echo "Installing Phase 36.1 CSS..."
if [ -f "/root/plazapanel_phase36_1_internal_pages_polish/static/css/phase36_1_internal_pages.css" ]; then
  cat "/root/plazapanel_phase36_1_internal_pages_polish/static/css/phase36_1_internal_pages.css" >> static/css/plazapanel.css
elif [ -f "static/css/phase36_1_internal_pages.css" ]; then
  cat "static/css/phase36_1_internal_pages.css" >> static/css/plazapanel.css
else
  echo "ERROR: Phase 36.1 CSS file missing."
  exit 1
fi

echo "Patching common internal-page rough spots..."
python - <<'PY'
from pathlib import Path
import re

# Remove duplicate Create Website button block because header already has one.
p = Path("templates/websites/index.html")
if p.exists():
    text = p.read_text()
    original = text
    text = re.sub(
        r"\n<div class=\"mb-6 flex justify-end\">\s*<a href=\"\{% url 'websites:create' %\}\"[\s\S]*?</a>\s*</div>\s*",
        "\n",
        text,
        count=1,
    )
    if text != original:
        p.write_text(text)
        print("Removed duplicate Create Website block from websites/index.html")

subtitle_updates = {
    "templates/server/overview.html": (
        "Read-only health metrics for this VPS. Phase 4 does not run provisioning commands or modify the server.",
        "Real-time read-only server health, service checks, uptime, and resource usage for this managed hosting node.",
    ),
    "templates/tasklog/index.html": (
        "Audit every server action before PlazaPanel begins real provisioning commands.",
        "Audit every website, database, SSL, backup, and server action performed through PlazaPanel.",
    ),
}
for file, (old, new) in subtitle_updates.items():
    path = Path(file)
    if path.exists():
        txt = path.read_text()
        if old in txt:
            path.write_text(txt.replace(old, new))
            print("Updated subtitle:", file)
PY

echo "Updating version label to Phase 36.1..."
python - <<'PY'
from pathlib import Path

p = Path("core/version.py")
if p.exists():
    text = p.read_text()
    text = text.replace("0.1.0-mvp-rc20", "0.1.0-mvp-rc20.1")
    text = text.replace("Phase 36", "Phase 36.1")
    text = text.replace(
        "Professional UI/UX Polish and Managed Hosting Workflow Cleanup",
        "Internal Pages UI Consistency and Workflow Polish"
    )
    p.write_text(text)
    print("Updated core/version.py")
PY

source env/bin/activate

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Running checks..."
python manage.py check

echo "Restarting PlazaPanel..."
systemctl restart plazapanel
sleep 2

echo "Verifying..."
python manage.py plazapanel_version
python manage.py plazapanel_check

echo "============================================================"
echo "Phase 36.1 installed. Hard-refresh browser with Ctrl+F5."
echo "Backups saved to: ${BACKUP_DIR}"
echo "============================================================"
