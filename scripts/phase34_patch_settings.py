#!/usr/bin/env python3
"""
Phase 34 settings patcher for PlazaPanel.

Run from the live PlazaPanel project root:

    python3 scripts/phase34_patch_settings.py

It appends an idempotent environment-driven production hardening block to core/settings.py.
It also creates a timestamped settings backup before modifying the file.
"""

from __future__ import annotations

from pathlib import Path
from datetime import datetime
import sys

PROJECT_ROOT = Path.cwd()
SETTINGS = PROJECT_ROOT / "core" / "settings.py"

START = "# === PHASE 34 LIVE HARDENING START ==="
END = "# === PHASE 34 LIVE HARDENING END ==="

BLOCK = r