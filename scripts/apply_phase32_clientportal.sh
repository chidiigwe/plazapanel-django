#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${1:-/opt/plazapanel/plazapanel_phase1}"
cd "$PROJECT_DIR"

python - <<'PY'
from pathlib import Path

settings = Path("core/settings.py")
urls = Path("core/urls.py")
base = Path("templates/base/dashboard_base.html")

text = settings.read_text()
if '"clientportal"' not in text and "'clientportal'" not in text:
    marker = "INSTALLED_APPS = ["
    if marker not in text:
        raise SystemExit("Could not find INSTALLED_APPS in core/settings.py")
    text = text.replace(marker, marker + "\n    'clientportal',", 1)
    settings.write_text(text)
    print("Added clientportal to INSTALLED_APPS.")
else:
    print("clientportal already in INSTALLED_APPS.")

url_text = urls.read_text()
if "clientportal.urls" not in url_text:
    if "from django.urls import include, path" not in url_text:
        url_text = url_text.replace("from django.urls import path, include", "from django.urls import include, path")
        url_text = url_text.replace("from django.urls import path", "from django.urls import include, path")
    insertion = "    path('client/', include('clientportal.urls')),"
    marker = "urlpatterns = ["
    if marker not in url_text:
        raise SystemExit("Could not find urlpatterns in core/urls.py")
    url_text = url_text.replace(marker, marker + "\n" + insertion, 1)
    urls.write_text(url_text)
    print("Added clientportal URL include.")
else:
    print("clientportal URLs already configured.")

if base.exists():
    b = base.read_text()
    if "clientportal:index" not in b:
        link = """
            <a class="pp-nav-link" href="{% url 'clientportal:index' %}">
                <span class="pp-nav-icon">✉</span><span class="pp-nav-text">Client Portal</span>
            </a>
"""
        target = """            <a class="pp-nav-link" href="{% url 'websites:index' %}">
                <span class="pp-nav-icon">◇</span><span class="pp-nav-text">Websites</span>
            </a>
"""
        if target in b:
            b = b.replace(target, target + link, 1)
        else:
            fallback = "{% url 'databases:index' %}"
            pos = b.find(fallback)
            if pos != -1:
                start = b.rfind("<a", 0, pos)
                b = b[:start] + link + b[start:]
        base.write_text(b)
        print("Added Client Portal link to sidebar.")
    else:
        print("Client Portal sidebar link already present.")
PY

python manage.py migrate
python manage.py check
python manage.py plazapanel_version
