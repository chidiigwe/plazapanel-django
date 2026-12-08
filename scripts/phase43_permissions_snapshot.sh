#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
echo "PlazaPanel Phase 43 permissions snapshot"
echo "Project: $PROJECT_DIR"
ls -ld /opt/plazapanel || true
ls -ld "$PROJECT_DIR" || true
ls -l "$PROJECT_DIR/.env" 2>/dev/null || true
ls -ld /var/www/plazapanel 2>/dev/null || true
ls -ld /var/backups/plazapanel 2>/dev/null || true
systemctl cat plazapanel || true
