#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-$(pwd)}"
RELEASE_ROOT="${2:-/opt/plazapanel/releases}"

cd "$PROJECT_ROOT"

if [[ ! -f "manage.py" ]]; then
  echo "ERROR: run from PlazaPanel project root or pass project root."
  echo "Usage: bash scripts/make_release.sh [/path/to/project] [/path/to/releases]"
  exit 1
fi

mkdir -p "$RELEASE_ROOT"

VERSION="0.1.0"
if [[ -f "config/branding.json" ]]; then
  DETECTED_VERSION="$(python3 - <<'PY'
import json
from pathlib import Path
try:
    data = json.loads(Path("config/branding.json").read_text())
    print(data.get("product_version", "0.1.0"))
except Exception:
    print("0.1.0")
PY
)"
  [[ -n "$DETECTED_VERSION" ]] && VERSION="$DETECTED_VERSION"
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
ARCHIVE_NAME="plazapanel-v${VERSION}-${STAMP}.tar.gz"
ARCHIVE_PATH="${RELEASE_ROOT}/${ARCHIVE_NAME}"

echo "============================================================"
echo "PlazaPanel Release Builder"
echo "============================================================"
echo "Project root:  $PROJECT_ROOT"
echo "Release root:  $RELEASE_ROOT"
echo "Version:       $VERSION"
echo "Archive:       $ARCHIVE_PATH"
echo

if [[ -d "env" && -x "env/bin/python" ]]; then
  echo "Running Django check..."
  env/bin/python manage.py check || true
  if env/bin/python manage.py help plazapanel_release_readiness >/dev/null 2>&1; then
    echo
    echo "Running release readiness..."
    env/bin/python manage.py plazapanel_release_readiness || true
  fi
fi

echo
echo "Creating clean archive..."

cd "$(dirname "$PROJECT_ROOT")"
PROJECT_BASENAME="$(basename "$PROJECT_ROOT")"

tar \
  --exclude="${PROJECT_BASENAME}/.env" \
  --exclude="${PROJECT_BASENAME}/.env*" \
  --exclude="${PROJECT_BASENAME}/db.sqlite3" \
  --exclude="${PROJECT_BASENAME}/*.sqlite3" \
  --exclude="${PROJECT_BASENAME}/env" \
  --exclude="${PROJECT_BASENAME}/venv" \
  --exclude="${PROJECT_BASENAME}/.venv" \
  --exclude="${PROJECT_BASENAME}/staticfiles" \
  --exclude="${PROJECT_BASENAME}/media/*" \
  --exclude="${PROJECT_BASENAME}/backups" \
  --exclude="${PROJECT_BASENAME}/logs" \
  --exclude="${PROJECT_BASENAME}/__pycache__" \
  --exclude="${PROJECT_BASENAME}/*/__pycache__" \
  --exclude="${PROJECT_BASENAME}/*/*/__pycache__" \
  --exclude="${PROJECT_BASENAME}/.git" \
  --exclude="${PROJECT_BASENAME}/.pytest_cache" \
  --exclude="${PROJECT_BASENAME}/.mypy_cache" \
  --exclude="${PROJECT_BASENAME}/*.bak" \
  --exclude="${PROJECT_BASENAME}/*.backup" \
  --exclude="${PROJECT_BASENAME}/core/urls.py.bak-*" \
  --exclude="${PROJECT_BASENAME}/config/branding.json" \
  -czf "$ARCHIVE_PATH" "$PROJECT_BASENAME"

echo
echo "Archive created:"
ls -lh "$ARCHIVE_PATH"

echo
echo "Archive safety check:"
if tar -tzf "$ARCHIVE_PATH" | grep -E "^${PROJECT_BASENAME}/(\.env|\.env[^/]*|db\.sqlite3|.*\.sqlite3|env/|venv/|\.venv/|staticfiles/|media/|backups/|logs/)" ; then
  echo "WARNING: Sensitive/runtime files may be present. Review archive before release."
else
  echo "PASS: common sensitive/runtime files excluded."
fi

echo
echo "Done."
