from __future__ import annotations

import subprocess
from pathlib import Path

from django.conf import settings


def _branding() -> dict:
    try:
        from brandkit.branding import get_branding
        return get_branding()
    except Exception:
        return {
            "product_name": "PlazaPanel",
            "product_version": "0.1.0",
            "product_stage": "Managed Hosting",
            "product_tagline": "Control Panel",
        }


def project_root() -> Path:
    return Path(settings.BASE_DIR)


def releases_root() -> Path:
    return Path("/opt/plazapanel/releases")


def latest_archives(limit: int = 10) -> list[dict]:
    root = releases_root()
    if not root.exists():
        return []
    archives = []
    for path in sorted(root.glob("plazapanel-v*.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True):
        stat = path.stat()
        archives.append({
            "name": path.name,
            "path": str(path),
            "size_mb": round(stat.st_size / 1024 / 1024, 2),
        })
        if len(archives) >= limit:
            break
    return archives


def run_release_readiness() -> tuple[bool, str]:
    try:
        from releasecheck.checks import run_all_checks, summarize
        checks = run_all_checks()
        summary = summarize(checks)
        ok = summary.get("failed", 1) == 0 and summary.get("warnings", 1) == 0
        return ok, f"{summary.get('score')}% ({summary.get('passed')}/{summary.get('total')} passed), warnings={summary.get('warnings')}, failures={summary.get('failed')}"
    except Exception as exc:
        return False, f"Release readiness unavailable: {exc}"


def git_short_hash() -> str:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(project_root()),
            text=True,
            capture_output=True,
            timeout=3,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return ""


def collect_release_info() -> dict:
    branding = _branding()
    readiness_ok, readiness_detail = run_release_readiness()
    root = project_root()
    return {
        "product_name": branding.get("product_name", "PlazaPanel"),
        "product_version": branding.get("product_version", "0.1.0"),
        "product_stage": branding.get("product_stage", "Managed Hosting"),
        "product_tagline": branding.get("product_tagline", "Control Panel"),
        "project_root": str(root),
        "releases_root": str(releases_root()),
        "installer_path": str(root / "installer" / "install_plazapanel.sh"),
        "installer_exists": (root / "installer" / "install_plazapanel.sh").exists(),
        "checklist_path": str(root / "docs" / "RELEASE_CHECKLIST.md"),
        "checklist_exists": (root / "docs" / "RELEASE_CHECKLIST.md").exists(),
        "make_release_script": str(root / "scripts" / "make_release.sh"),
        "make_release_script_exists": (root / "scripts" / "make_release.sh").exists(),
        "readiness_ok": readiness_ok,
        "readiness_detail": readiness_detail,
        "git_short_hash": git_short_hash(),
        "archives": latest_archives(),
    }
