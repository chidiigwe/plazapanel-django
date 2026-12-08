#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
BACKUP_ROOT="${PLAZAPANEL_BACKUP_ROOT:-/var/backups/plazapanel}"
echo "PlazaPanel Phase 47 backup scheduling snapshot"
echo "Date: $(date -Is)"
echo "Project: $PROJECT_DIR"
echo "Backup root: $BACKUP_ROOT"
echo
if [ -d "$BACKUP_ROOT" ]; then
  echo "Backup root listing:"
  find "$BACKUP_ROOT" -maxdepth 3 -type f -printf '%TY-%Tm-%Td %TH:%TM %s %p
' 2>/dev/null | sort | tail -50 || true
else
  echo "Backup root does not exist."
fi
echo
echo "Systemd backup schedule files:"
ls -la /etc/systemd/system/plazapanel-backup-schedule.* 2>/dev/null || true
echo
echo "Cron backup schedule file:"
ls -la /etc/cron.d/plazapanel-backups 2>/dev/null || true
