from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings


DEFAULT_BRANDING = {
    "product_name": "PlazaPanel",
    "product_version": "0.1.0",
    "product_stage": "Managed Hosting",
    "product_tagline": "Control Panel",
    "company_name": "Website Plaza",
    "support_email": "",
    "support_url": "",
    "primary_domain": "",
    "footer_note": "Managed hosting operations made simple.",
}


def branding_config_path() -> Path:
    return Path(settings.BASE_DIR) / "config" / "branding.json"


def get_branding() -> dict:
    data = DEFAULT_BRANDING.copy()
    path = branding_config_path()

    if path.exists():
        try:
            loaded = json.loads(path.read_text())
            if isinstance(loaded, dict):
                for key, value in loaded.items():
                    if key in data:
                        data[key] = str(value)
        except Exception:
            pass

    return data


def save_branding(payload: dict) -> dict:
    data = DEFAULT_BRANDING.copy()

    for key in data:
        if key in payload:
            data[key] = str(payload.get(key, "")).strip()

    path = branding_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return data
