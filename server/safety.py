"""Shared safety helpers for PlazaPanel provisioning.

Phase 14 centralizes validation so every real action uses the same rules.
These helpers are intentionally small and conservative.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from django.conf import settings


class SafetyError(ValueError):
    """Raised when a value is unsafe for server provisioning."""


DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?!-)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
MYSQL_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")


def normalize_domain(value: str) -> str:
    domain = (value or '').strip().lower()
    domain = domain.removeprefix('http://').removeprefix('https://')
    domain = domain.split('/')[0].split(':')[0].strip('.')
    return domain


def validate_domain(value: str) -> str:
    domain = normalize_domain(value)
    if not DOMAIN_RE.match(domain):
        raise SafetyError('Invalid or unsafe domain name.')
    if '..' in domain or '/' in domain or '\\' in domain:
        raise SafetyError('Domain contains unsafe characters.')
    return domain


def validate_mysql_identifier(value: str) -> str:
    identifier = (value or '').strip()
    if not MYSQL_IDENTIFIER_RE.match(identifier):
        raise SafetyError('Invalid MySQL identifier. Use only letters, numbers, and underscores, up to 64 characters.')
    return identifier


def safe_path_under(path: str | Path, allowed_root: str | Path, *, label: str = 'Path') -> Path:
    resolved = Path(path).resolve()
    root = Path(allowed_root).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise SafetyError(f'{label} must stay under {root}.') from exc
    return resolved


def sanitize_command_for_log(parts: Iterable[object]) -> str:
    """Return a redacted display command suitable for ServerTask.command."""
    redacted = []
    hide_next = False
    for raw in parts:
        part = str(raw)
        if hide_next:
            redacted.append('********')
            hide_next = False
            continue
        lowered = part.lower()
        if lowered in {'--password', '-p', '--password='}:
            redacted.append(part)
            hide_next = True
        elif lowered.startswith('--password='):
            redacted.append('--password=********')
        elif lowered.startswith('-p') and len(part) > 2:
            redacted.append('-p********')
        elif 'password=' in lowered or 'mysql_pwd' in lowered:
            redacted.append('[redacted]')
        else:
            redacted.append(part)
    return ' '.join(redacted)


def global_provisioning_enabled() -> bool:
    return bool(getattr(settings, 'PLAZAPANEL_PROVISIONING_ENABLED', False))
