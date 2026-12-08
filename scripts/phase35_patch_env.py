#!/usr/bin/env python3
from pathlib import Path
import sys

if len(sys.argv) < 3:
    raise SystemExit("Usage: phase35_patch_env.py <domain> <enable_hardening_y_or_n>")

domain = sys.argv[1].strip().strip("/")
enable = sys.argv[2].strip().lower() in {"y", "yes", "true", "1"}

env_path = Path(".env")
text = env_path.read_text()

hosts = [
    "127.0.0.1",
    "localhost",
    "0.0.0.0",
    "10.42.0.191",
    "104.225.219.37",
    domain,
]
if domain.startswith("www."):
    hosts.append(domain[4:])
else:
    hosts.append("www." + domain)

origins = [
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://10.42.0.191:8000",
    "http://104.225.219.37:8000",
    f"https://{domain}",
]
if domain.startswith("www."):
    origins.append(f"https://{domain[4:]}")
else:
    origins.append(f"https://www.{domain}")

updates = {
    "PLAZAPANEL_PUBLIC_DOMAIN": domain,
    "ALLOWED_HOSTS": ",".join(dict.fromkeys(hosts)),
    "CSRF_TRUSTED_ORIGINS": ",".join(dict.fromkeys(origins)),
    "PLAZAPANEL_SSL_PROVISIONING_ENABLED": "True",
    "SECURE_PROXY_SSL_HEADER": "HTTP_X_FORWARDED_PROTO,https",
}

if enable:
    updates.update({
        "SECURE_SSL_REDIRECT": "True",
        "SESSION_COOKIE_SECURE": "True",
        "CSRF_COOKIE_SECURE": "True",
        "SECURE_HSTS_SECONDS": "31536000",
    })
else:
    updates.update({
        "SECURE_SSL_REDIRECT": "False",
        "SESSION_COOKIE_SECURE": "False",
        "CSRF_COOKIE_SECURE": "False",
        "SECURE_HSTS_SECONDS": "0",
    })

lines = text.splitlines()
seen = set()
new_lines = []

for line in lines:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in line:
        new_lines.append(line)
        continue
    key = line.split("=", 1)[0].strip()
    if key in updates:
        new_lines.append(f"{key}={updates[key]}")
        seen.add(key)
    else:
        new_lines.append(line)

for key, value in updates.items():
    if key not in seen:
        new_lines.append(f"{key}={value}")

env_path.write_text("\n".join(new_lines) + "\n")
print("Updated .env for Phase 35.")
print("Strict hardening enabled:", enable)
