#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"

python - <<'PY'
from pathlib import Path

# Ensure clientportal app and URL remain configured.
settings = Path("core/settings.py")
urls = Path("core/urls.py")
base = Path("templates/base/dashboard_base.html")

text = settings.read_text()
if '"clientportal"' not in text and "'clientportal'" not in text:
    marker = "INSTALLED_APPS = ["
    text = text.replace(marker, marker + "\n    'clientportal',", 1)
    settings.write_text(text)
    print("Added clientportal to INSTALLED_APPS.")

url_text = urls.read_text()
if "clientportal.urls" not in url_text:
    if "from django.urls import include, path" not in url_text:
        url_text = url_text.replace("from django.urls import path, include", "from django.urls import include, path")
        url_text = url_text.replace("from django.urls import path", "from django.urls import include, path")
    url_text = url_text.replace("urlpatterns = [", "urlpatterns = [\n    path('client/', include('clientportal.urls')),", 1)
    urls.write_text(url_text)
    print("Added clientportal URLs.")

# Make version context fallback safe if an older template remains.
if base.exists():
    b = base.read_text()
    b = b.replace('{{ PLAZAPANEL_RELEASE_STAGE|default:PLAZAPANEL_STAGE|default:"Managed Hosting" }}', '{{ PLAZAPANEL_RELEASE_STAGE|default:"Managed Hosting" }}')
    base.write_text(b)
PY

python manage.py makemigrations clientportal
python manage.py migrate
python manage.py check
python manage.py plazapanel_version
python manage.py plazapanel_access_check
