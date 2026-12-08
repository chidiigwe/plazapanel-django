#!/usr/bin/env python3
from pathlib import Path

p = Path("core/settings.py")
text = p.read_text()

# Ensure WhiteNoise middleware.
if "whitenoise.middleware.WhiteNoiseMiddleware" not in text:
    text = text.replace(
        "'django.middleware.security.SecurityMiddleware',",
        "'django.middleware.security.SecurityMiddleware',\n    'whitenoise.middleware.WhiteNoiseMiddleware',"
    )
    text = text.replace(
        '"django.middleware.security.SecurityMiddleware",',
        '"django.middleware.security.SecurityMiddleware",\n    "whitenoise.middleware.WhiteNoiseMiddleware",'
    )

if "CompressedManifestStaticFilesStorage" not in text:
    text += '''

# Phase 35: production static files through WhiteNoise.
STORAGES = {
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}
'''

# Add SECURE_PROXY_SSL_HEADER env support if not present.
if "SECURE_PROXY_SSL_HEADER" not in text:
    text += '''

# Phase 35: recognize HTTPS forwarded by reverse proxies.
_secure_proxy_ssl_header = env("SECURE_PROXY_SSL_HEADER", default="")
if _secure_proxy_ssl_header and "," in _secure_proxy_ssl_header:
    _header, _value = [part.strip() for part in _secure_proxy_ssl_header.split(",", 1)]
    SECURE_PROXY_SSL_HEADER = (_header, _value)
'''

# Version usually lives in core/version.py, but patch settings fallback too.
replacements = {
    "0.1.0-mvp-rc18": "0.1.0-mvp-rc19",
    "Phase 34": "Phase 35",
    "Live Hardening, Static Files, and Production Cleanup": "HTTPS, SSL Automation, and Public Domain Hardening",
    "Phase 34 · Live Hardening, Static Files, and Production Cleanup": "Phase 35 · HTTPS, SSL Automation, and Public Domain Hardening",
}
for old, new in replacements.items():
    text = text.replace(old, new)

p.write_text(text)

version = Path("core/version.py")
if version.exists():
    vtext = version.read_text()
    for old, new in replacements.items():
        vtext = vtext.replace(old, new)
    version.write_text(vtext)
    print("Patched core/version.py.")

print("Patched core/settings.py.")
