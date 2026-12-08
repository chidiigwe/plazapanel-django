from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Iterable

from django.apps import apps
from django.conf import settings
from django.utils import timezone


PHASE38_BACKUP_ROOT = Path(getattr(settings, "PLAZAPANEL_SERVERFILES_BACKUP_ROOT", "/root/plazapanel-serverfile-backups"))

DANGEROUS_EXACT = {
    "/etc/shadow",
    "/etc/gshadow",
    "/etc/sudoers",
    "/etc/passwd-",
    "/etc/group-",
}

DANGEROUS_PARTS = {
    "/root/.ssh/",
    "/etc/ssh/",
    "/etc/ssl/private/",
    "/etc/letsencrypt/live/",
    "/etc/letsencrypt/archive/",
}

DANGEROUS_SUFFIXES = {
    ".key",
    ".pem",
    ".p12",
    ".pfx",
    ".crt",
    ".csr",
}

HIGH_RISK_PARTS = {
    "/etc/nginx/",
    "/etc/apache2/",
    "/etc/systemd/",
    "/etc/postgresql/",
    "/etc/mysql/",
    "/var/spool/cron/",
    "/root/",
}


@dataclass
class PathRisk:
    level: str
    label: str
    message: str
    read_only: bool = False


def _as_path(path) -> Path:
    return Path(str(path)).expanduser().resolve()


def get_path_risk(path) -> PathRisk:
    p = _as_path(path)
    s = str(p)
    lower = s.lower()

    if s in DANGEROUS_EXACT or any(part in s + "/" for part in DANGEROUS_PARTS) or any(lower.endswith(suf) for suf in DANGEROUS_SUFFIXES):
        return PathRisk(
            level="blocked",
            label="Protected system file",
            message="This path contains credentials, private keys, or critical account/security data. Browser editing is blocked.",
            read_only=True,
        )

    if any(part in s + "/" for part in HIGH_RISK_PARTS) or lower.endswith(".env"):
        return PathRisk(
            level="high",
            label="High-risk server file",
            message="Changes here may break Nginx, Apache, systemd, databases, SSH, or application configuration. A backup should be created before saving.",
            read_only=False,
        )

    if s.startswith("/var/www/") or s.startswith("/home/") or s.startswith("/opt/"):
        return PathRisk(
            level="normal",
            label="Managed server file",
            message="This file is within a common website/application path. PlazaPanel will still preserve backups before supported changes.",
            read_only=False,
        )

    return PathRisk(
        level="caution",
        label="Server file",
        message="Review carefully before changing this file.",
        read_only=False,
    )


def safe_backup_path(original_path: Path, action: str) -> Path:
    original_path = _as_path(original_path)
    now = timezone.now().strftime("%Y%m%d-%H%M%S")
    clean_action = "".join(c for c in str(action) if c.isalnum() or c in "-_")[:32] or "change"
    relative = str(original_path).lstrip("/").replace("/", "__")
    return PHASE38_BACKUP_ROOT / clean_action / now / relative


def backup_before_change(path, action: str = "edit") -> Path | None:
    p = _as_path(path)
    if not p.exists():
        return None
    backup = safe_backup_path(p, action)
    backup.parent.mkdir(parents=True, exist_ok=True)
    if p.is_dir():
        shutil.copytree(p, backup)
    else:
        shutil.copy2(p, backup)
    meta = {
        "original_path": str(p),
        "backup_path": str(backup),
        "action": action,
        "created_at": timezone.now().isoformat(),
    }
    (backup.parent / (backup.name + ".metadata.json")).write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return backup


def list_recent_backups(limit: int = 40) -> list[dict]:
    root = PHASE38_BACKUP_ROOT
    if not root.exists():
        return []
    metas = sorted(root.rglob("*.metadata.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    rows = []
    for meta in metas:
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except Exception:
            continue
        data["metadata_path"] = str(meta)
        rows.append(data)
    return rows


def log_server_file_action(user, action: str, path, status: str = "success", message: str = "", metadata: dict | None = None):
    """Best-effort task logging without depending on a fixed TaskLog schema."""
    metadata = metadata or {}
    metadata.update({"path": str(path), "phase": "38.2", "module": "serverfiles"})

    # Try common TaskLog app/model names.
    model_candidates = [
        ("tasklog", "TaskLog"),
        ("tasklogs", "TaskLog"),
        ("server", "TaskLog"),
    ]
    TaskLog = None
    for app_label, model_name in model_candidates:
        try:
            TaskLog = apps.get_model(app_label, model_name)
            break
        except Exception:
            TaskLog = None

    if TaskLog is None:
        return None

    title = f"Server file {action}: {path}"
    payloads = [
        {"title": title, "status": status, "message": message, "metadata": metadata, "user": user if getattr(user, "is_authenticated", False) else None},
        {"title": title, "status": status, "details": message, "metadata": metadata},
        {"title": title, "status": status},
    ]
    for payload in payloads:
        try:
            return TaskLog.objects.create(**payload)
        except Exception:
            continue
    return None
