#!/usr/bin/env bash
set -euo pipefail
PROJECT_DIR="${PROJECT_DIR:-/opt/plazapanel/plazapanel_phase1}"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/env}"
cd "$PROJECT_DIR"
"$VENV_DIR/bin/python" manage.py shell -c "from websites.models import Website; from websites.php_vhost import find_vhost_files, extract_php_socket_from_vhost; [print(w.domain, w.php_version, [str(p) for p in find_vhost_files(w.domain)], extract_php_socket_from_vhost(w.domain)) for w in Website.objects.all().order_by('domain')]"
