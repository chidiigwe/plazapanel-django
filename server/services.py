"""Read-only server information helpers for PlazaPanel.

Phase 4 intentionally gathers safe read-only metrics only. It does not create,
modify, delete, restart, or reload anything on the server.
"""

from __future__ import annotations

import os
import platform
import shutil
import socket
import subprocess
import time
from dataclasses import dataclass
from datetime import timedelta
from typing import Iterable

import psutil


@dataclass(frozen=True)
class ServiceStatus:
    name: str
    unit: str
    status: str
    label: str
    description: str = ""

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def badge_class(self) -> str:
        if self.status == "active":
            return "bg-emerald-400/10 border-emerald-400/20 text-emerald-100"
        if self.status in {"inactive", "failed"}:
            return "bg-red-400/10 border-red-400/20 text-red-100"
        return "bg-amber-300/10 border-amber-300/20 text-amber-100"


def _format_bytes(num_bytes: int | float) -> str:
    """Return a human-readable byte value."""
    value = float(num_bytes)
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if value < 1024 or unit == "PB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} PB"


def _read_os_pretty_name() -> str:
    """Read PRETTY_NAME from /etc/os-release when available."""
    os_release = "/etc/os-release"
    try:
        with open(os_release, "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("PRETTY_NAME="):
                    return line.strip().split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return f"{platform.system()} {platform.release()}"


def _get_primary_ip() -> str:
    """Best-effort local primary IP detection without external network calls."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            # This does not send packets; it asks the OS which local address would be used.
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "Unavailable"


def _format_uptime() -> str:
    boot_time = psutil.boot_time()
    seconds = max(0, int(time.time() - boot_time))
    delta = timedelta(seconds=seconds)
    days = delta.days
    hours, remainder = divmod(delta.seconds, 3600)
    minutes, _ = divmod(remainder, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days} day{'s' if days != 1 else ''}")
    if hours:
        parts.append(f"{hours} hour{'s' if hours != 1 else ''}")
    parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    return ", ".join(parts)


def _systemctl_status(unit_names: Iterable[str]) -> tuple[str, str]:
    """Return first available systemd unit status from a list of candidates.

    Returns (unit, status). Status can be active, inactive, failed, not-found,
    systemctl-unavailable, or unknown.
    """
    if shutil.which("systemctl") is None:
        return (", ".join(unit_names), "systemctl-unavailable")

    for unit in unit_names:
        try:
            result = subprocess.run(
                ["systemctl", "is-active", unit],
                check=False,
                capture_output=True,
                text=True,
                timeout=3,
            )
        except (OSError, subprocess.TimeoutExpired):
            return (unit, "unknown")

        status = (result.stdout or result.stderr or "unknown").strip()
        if result.returncode == 0 and status == "active":
            return (unit, "active")
        if status in {"inactive", "failed", "activating", "deactivating"}:
            return (unit, status)

    return (", ".join(unit_names), "not-found")


def get_plazapanel_service_status() -> ServiceStatus:
    """Return read-only systemd status for the PlazaPanel Gunicorn service."""
    unit, status = _systemctl_status(["plazapanel"])
    label = status.replace("-", " ").title()
    return ServiceStatus(
        name="PlazaPanel",
        unit=unit,
        status=status,
        label=label,
        description="Gunicorn/systemd service for the PlazaPanel Django control panel",
    )


def get_service_statuses() -> list[ServiceStatus]:
    """Get read-only statuses for web server, MariaDB, and PHP-FPM."""
    checks = [
        ("Nginx", ["nginx"], "Reverse proxy / web server"),
        ("Apache", ["apache2", "httpd"], "Alternative web server"),
        ("MariaDB", ["mariadb", "mysql"], "Database server"),
        ("PHP-FPM", ["php8.3-fpm", "php8.2-fpm", "php8.1-fpm", "php-fpm"], "PHP application runtime"),
    ]
    statuses: list[ServiceStatus] = []
    for name, units, description in checks:
        unit, status = _systemctl_status(units)
        label = status.replace("-", " ").title()
        statuses.append(ServiceStatus(name=name, unit=unit, status=status, label=label, description=description))
    return statuses


def get_server_metrics() -> dict:
    """Collect safe read-only server metrics for dashboard display."""
    cpu_percent = psutil.cpu_percent(interval=0.25)
    memory = psutil.virtual_memory()
    disk_path = "/"
    disk = psutil.disk_usage(disk_path)
    load_average = None
    if hasattr(os, "getloadavg"):
        try:
            load_average = os.getloadavg()
        except OSError:
            load_average = None

    return {
        "hostname": socket.gethostname(),
        "primary_ip": _get_primary_ip(),
        "os_version": _read_os_pretty_name(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "cpu_percent": round(cpu_percent, 1),
        "cpu_count": psutil.cpu_count(logical=True) or 0,
        "memory_total": _format_bytes(memory.total),
        "memory_used": _format_bytes(memory.used),
        "memory_percent": round(memory.percent, 1),
        "disk_path": disk_path,
        "disk_total": _format_bytes(disk.total),
        "disk_used": _format_bytes(disk.used),
        "disk_free": _format_bytes(disk.free),
        "disk_percent": round(disk.percent, 1),
        "uptime": _format_uptime(),
        "load_average": load_average,
    }


def get_server_info_items(metrics: dict) -> list[dict]:
    """Convert metrics into template-friendly info cards."""
    return [
        {"label": "Hostname", "value": metrics["hostname"], "hint": "Current server hostname"},
        {"label": "Server IP", "value": metrics["primary_ip"], "hint": "Best-effort primary local IP"},
        {"label": "OS Version", "value": metrics["os_version"], "hint": f"Kernel: {metrics['kernel']}"},
        {"label": "Architecture", "value": metrics["architecture"], "hint": "CPU architecture"},
        {"label": "CPU Usage", "value": f"{metrics['cpu_percent']}%", "hint": f"{metrics['cpu_count']} logical CPU(s)"},
        {"label": "RAM Usage", "value": f"{metrics['memory_percent']}%", "hint": f"{metrics['memory_used']} of {metrics['memory_total']} used"},
        {"label": "Disk Usage", "value": f"{metrics['disk_percent']}%", "hint": f"{metrics['disk_used']} of {metrics['disk_total']} used"},
        {"label": "Uptime", "value": metrics["uptime"], "hint": "Time since last boot"},
    ]
