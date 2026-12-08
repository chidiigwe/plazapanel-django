#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
OUT="${OUT:-/root/plazapanel-phase48-permission-snapshot-$(date +%Y%m%d-%H%M%S).txt}"

{
  echo "PlazaPanel Phase 48 Permission Snapshot"
  echo "Generated: $(date -Is)"
  echo
  cd "$PROJECT_DIR"
  source env/bin/activate
  python manage.py shell -c "from django.contrib.auth import get_user_model; from django.contrib.auth.models import Group; User=get_user_model(); print('Users:', User.objects.count()); print('Staff:', User.objects.filter(is_staff=True).count()); print('Superusers:', User.objects.filter(is_superuser=True).count()); print('Groups:', list(Group.objects.values_list('name', flat=True)))"
  echo
  for app in websites databases sslmanager backups tasklog serverfiles clientportal accounts; do
    if [ -d "$app" ]; then
      echo "== $app =="
      find "$app" -maxdepth 2 -type f \( -name "views.py" -o -name "models.py" -o -name "urls.py" -o -name "admin.py" \) -print
      echo
    fi
  done
} | tee "$OUT"

echo "Snapshot saved to: $OUT"
