#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"

python - <<'PY'
from pathlib import Path

# Keep clientportal installed and routed.
settings = Path("core/settings.py")
urls = Path("core/urls.py")
base = Path("templates/base/dashboard_base.html")

text = settings.read_text()
if '"clientportal"' not in text and "'clientportal'" not in text:
    text = text.replace("INSTALLED_APPS = [", "INSTALLED_APPS = [\n    'clientportal',", 1)
    settings.write_text(text)

url_text = urls.read_text()
if "clientportal.urls" not in url_text:
    if "from django.urls import include, path" not in url_text:
        url_text = url_text.replace("from django.urls import path, include", "from django.urls import include, path")
        url_text = url_text.replace("from django.urls import path", "from django.urls import include, path")
    url_text = url_text.replace("urlpatterns = [", "urlpatterns = [\n    path('client/', include('clientportal.urls')),", 1)
    urls.write_text(url_text)

# Add Clients link to sidebar if the current base template has Client Portal but not Clients.
if base.exists():
    b = base.read_text()
    if "clientportal:client_list" not in b and "clientportal:index" in b:
        link = """
            <a class="pp-nav-link" href="{% url 'clientportal:client_list' %}">
                <span class="pp-nav-icon">👥</span><span class="pp-nav-text">Clients</span>
            </a>
"""
        marker = "{% url 'clientportal:index' %}"
        pos = b.find(marker)
        if pos != -1:
            end = b.find("</a>", pos)
            if end != -1:
                b = b[:end+4] + link + b[end+4:]
                base.write_text(b)
PY

python manage.py makemigrations clientportal
python manage.py migrate
python manage.py check
python manage.py plazapanel_version
python manage.py plazapanel_access_check || true
