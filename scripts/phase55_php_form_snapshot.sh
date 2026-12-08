#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"
echo "=== forms references ==="
grep -R "php_version\|save_apply_php\|_save_apply_php" -n websites/forms.py websites/views.py websites/urls.py templates/websites 2>/dev/null || true
echo "=== website php values ==="
env/bin/python manage.py shell -c "from websites.models import Website; [print(w.domain, w.php_version) for w in Website.objects.all().order_by('domain')]"
