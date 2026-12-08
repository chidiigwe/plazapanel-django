#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"

cd "$PROJECT_DIR"
for file in websites/views.py databases/views.py sslmanager/views.py backups/views.py tasklog/views.py serverfiles/views.py; do
  echo "============================================================"
  echo "$file"
  echo "============================================================"
  grep -nE "resource_queryset_for_user|get_resource_or_403|ensure_object_access|ensure_destructive_access|ensure_server_file_access|filter_queryset_for_user|user_can_access_object|user_can_perform_destructive_action|PermissionDenied" "$file" || true
done
