#!/usr/bin/env bash
set -Eeuo pipefail

APP_DIR="${PLAZAPANEL_APP_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${PLAZAPANEL_VENV_DIR:-$APP_DIR/env}"
SERVICE="${PLAZAPANEL_SERVICE:-plazapanel}"
RELEASES_DIR="${PLAZAPANEL_RELEASES_DIR:-/opt/plazapanel/releases}"
UPDATE_BACKUPS_DIR="${PLAZAPANEL_UPDATE_BACKUPS_DIR:-/opt/plazapanel/backups/updates}"
LOG_DIR="${PLAZAPANEL_UPDATE_LOG_DIR:-/opt/plazapanel/logs}"
RELEASE_ARCHIVE=""
DRY_RUN="false"
SKIP_TESTS="false"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG_FILE="$LOG_DIR/update-$STAMP.log"
BACKUP_DIR="$UPDATE_BACKUPS_DIR/app-backup-$STAMP"
STAGING_DIR="$RELEASES_DIR/staging-$STAMP"
ROLLBACK_NEEDED="false"

usage() {
  cat <<EOF
Usage: $0 --release-archive /path/to/plazapanel-release.zip [--dry-run] [--skip-tests]

Safe PlazaPanel update workflow:
  1. backs up current app files
  2. unpacks release into staging
  3. overlays release files into the live app
  4. installs requirements if requirements.txt changed
  5. runs migrations, collectstatic, checks, audits
  6. restarts PlazaPanel
  7. rolls back automatically if a critical step fails

Do not use this against an untrusted release archive.
EOF
}

log() { echo "[$(date '+%F %T')] $*" | tee -a "$LOG_FILE"; }
fail() { log "ERROR: $*"; exit 1; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --release-archive) RELEASE_ARCHIVE="${2:-}"; shift 2 ;;
    --dry-run) DRY_RUN="true"; shift ;;
    --skip-tests) SKIP_TESTS="true"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) fail "Unknown argument: $1" ;;
  esac
done

mkdir -p "$RELEASES_DIR" "$UPDATE_BACKUPS_DIR" "$LOG_DIR"
exec > >(tee -a "$LOG_FILE") 2>&1

run_cmd() {
  log "+ $*"
  if [[ "$DRY_RUN" == "true" ]]; then
    return 0
  fi
  "$@"
}

backup_current_app() {
  log "Creating pre-update backup: $BACKUP_DIR"
  if [[ "$DRY_RUN" == "true" ]]; then
    return 0
  fi
  mkdir -p "$BACKUP_DIR"
  rsync -a --delete \
    --exclude 'env/' \
    --exclude 'staticfiles/' \
    --exclude '__pycache__/' \
    --exclude '*.pyc' \
    "$APP_DIR/" "$BACKUP_DIR/app/"
  cp -a /etc/systemd/system/${SERVICE}.service "$BACKUP_DIR/${SERVICE}.service.bak" 2>/dev/null || true
}

health_check() {
  log "Running post-update health checks"
  run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" check
  run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" phase39_launch_audit --strict
  if "$VENV_DIR/bin/python" "$APP_DIR/manage.py" help | grep -q phase40_product_structure_audit; then
    run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" phase40_product_structure_audit --strict
  fi
  if "$VENV_DIR/bin/python" "$APP_DIR/manage.py" help | grep -q phase41_installer_audit; then
    run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" phase41_installer_audit --strict
  fi
  if "$VENV_DIR/bin/python" "$APP_DIR/manage.py" help | grep -q phase42_update_audit; then
    run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" phase42_update_audit --strict
  fi
  run_cmd systemctl is-active --quiet "$SERVICE"
}

rollback() {
  if [[ "$ROLLBACK_NEEDED" != "true" ]]; then
    return 0
  fi
  log "Starting rollback from $BACKUP_DIR"
  if [[ "$DRY_RUN" == "true" ]]; then
    log "Dry run: rollback skipped."
    return 0
  fi
  if [[ ! -d "$BACKUP_DIR/app" ]]; then
    log "No rollback app backup found at $BACKUP_DIR/app"
    return 1
  fi
  rsync -a --delete "$BACKUP_DIR/app/" "$APP_DIR/"
  if [[ -f "$BACKUP_DIR/${SERVICE}.service.bak" ]]; then
    cp -a "$BACKUP_DIR/${SERVICE}.service.bak" "/etc/systemd/system/${SERVICE}.service"
    systemctl daemon-reload
  fi
  systemctl restart "$SERVICE" || true
  log "Rollback completed. Review $LOG_FILE"
}

trap 'code=$?; if [[ $code -ne 0 ]]; then log "Update failed with exit code $code"; rollback || true; fi; exit $code' EXIT

[[ -n "$RELEASE_ARCHIVE" ]] || fail "--release-archive is required"
[[ -f "$RELEASE_ARCHIVE" ]] || fail "Release archive not found: $RELEASE_ARCHIVE"
[[ -d "$APP_DIR" ]] || fail "APP_DIR does not exist: $APP_DIR"
[[ -x "$VENV_DIR/bin/python" ]] || fail "Python venv not found: $VENV_DIR"

log "PlazaPanel update starting"
log "App dir: $APP_DIR"
log "Archive: $RELEASE_ARCHIVE"
log "Dry run: $DRY_RUN"

backup_current_app
ROLLBACK_NEEDED="true"

log "Preparing staging directory: $STAGING_DIR"
run_cmd rm -rf "$STAGING_DIR"
run_cmd mkdir -p "$STAGING_DIR"
if [[ "$DRY_RUN" != "true" ]]; then
  case "$RELEASE_ARCHIVE" in
    *.zip) unzip -q "$RELEASE_ARCHIVE" -d "$STAGING_DIR" ;;
    *.tar.gz|*.tgz) tar -xzf "$RELEASE_ARCHIVE" -C "$STAGING_DIR" ;;
    *) fail "Unsupported archive type. Use .zip or .tar.gz" ;;
  esac
fi

SOURCE_DIR="$STAGING_DIR"
if [[ "$DRY_RUN" != "true" ]]; then
  # If archive has one top-level directory, use it as source.
  mapfile -t entries < <(find "$STAGING_DIR" -mindepth 1 -maxdepth 1 -type d)
  if [[ "${#entries[@]}" -eq 1 ]]; then
    SOURCE_DIR="${entries[0]}"
  fi
fi

log "Overlaying release files from $SOURCE_DIR"
run_cmd rsync -a \
  --exclude 'env/' \
  --exclude '.env' \
  --exclude 'db.sqlite3' \
  --exclude 'media/' \
  --exclude 'staticfiles/' \
  "$SOURCE_DIR/" "$APP_DIR/"

if [[ -f "$APP_DIR/requirements.txt" ]]; then
  run_cmd "$VENV_DIR/bin/pip" install -r "$APP_DIR/requirements.txt"
fi

run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" migrate --noinput
if [[ "$SKIP_TESTS" != "true" ]]; then
  run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" check
fi
run_cmd "$VENV_DIR/bin/python" "$APP_DIR/manage.py" collectstatic --noinput
run_cmd systemctl restart "$SERVICE"
sleep 3
health_check
ROLLBACK_NEEDED="false"
log "PlazaPanel update completed successfully."
