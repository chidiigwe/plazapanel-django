"""PHP version discovery for PlazaPanel.

Phase 23 is read-only except when website provisioning regenerates an Nginx vhost.
The manager detects installed PHP/FPM versions and recommends how to install missing
extensions per version.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

REQUIRED_EXTENSIONS = [
    ("pdo_mysql", "WordPress, Laravel, database-backed PHP sites"),
    ("mysqli", "WordPress and legacy PHP apps"),
    ("mysqlnd", "PHP MySQL native driver"),
    ("curl", "WordPress updates and API calls"),
    ("mbstring", "Laravel and modern PHP apps"),
    ("xml", "Composer apps and XML processing"),
    ("zip", "Plugin/theme installs and archive handling"),
    ("gd", "Image processing"),
    ("intl", "Internationalization"),
    ("Zend OPcache", "PHP performance"),
    ("fileinfo", "Upload/file MIME detection"),
]

COMMON_PHP_VERSIONS = ["8.4", "8.3", "8.2", "8.1", "8.0", "7.4"]


@dataclass
class PHPExtensionStatus:
    name: str
    required_for: str
    loaded: bool
    recommendation: str = ""

    @property
    def status(self) -> str:
        return "ready" if self.loaded else "missing"

    @property
    def badge_class(self) -> str:
        if self.loaded:
            return "border-emerald-400/20 bg-emerald-400/10 text-emerald-200"
        return "border-red-400/20 bg-red-400/10 text-red-200"


@dataclass
class PHPVersionInfo:
    version: str
    php_binary: str
    fpm_service: str
    fpm_socket: str
    cli_available: bool = False
    fpm_active: bool = False
    fpm_socket_exists: bool = False
    version_output: str = ""
    extensions: list[PHPExtensionStatus] = field(default_factory=list)

    @property
    def ready_extensions(self) -> int:
        return sum(1 for ext in self.extensions if ext.loaded)

    @property
    def total_extensions(self) -> int:
        return len(self.extensions)

    @property
    def percent_ready(self) -> int:
        total_checks = self.total_extensions + 3
        ready = self.ready_extensions + int(self.cli_available) + int(self.fpm_active) + int(self.fpm_socket_exists)
        return round((ready / total_checks) * 100) if total_checks else 0

    @property
    def is_usable_for_sites(self) -> bool:
        return self.cli_available and self.fpm_active and self.fpm_socket_exists

    @property
    def status_label(self) -> str:
        if self.is_usable_for_sites:
            return "Usable"
        if self.cli_available or self.fpm_active or self.fpm_socket_exists:
            return "Partial"
        return "Missing"

    @property
    def status_class(self) -> str:
        if self.is_usable_for_sites:
            return "status-success"
        if self.cli_available or self.fpm_active or self.fpm_socket_exists:
            return "status-running"
        return "status-failed"


def _run(args: Iterable[str], timeout: int = 5) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(list(args), check=False, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _systemctl_active(unit: str) -> bool:
    if shutil.which("systemctl") is None:
        return False
    result = _run(["systemctl", "is-active", unit])
    return bool(result and result.returncode == 0 and result.stdout.strip() == "active")


def _php_modules(binary: str) -> set[str]:
    if shutil.which(binary) is None:
        return set()
    result = _run([binary, "-m"])
    if not result or result.returncode != 0:
        return set()
    return {line.strip().lower() for line in result.stdout.splitlines() if line.strip()}


def _php_version_output(binary: str) -> str:
    if shutil.which(binary) is None:
        return ""
    result = _run([binary, "-v"])
    if not result:
        return "Installed, version unavailable"
    lines = (result.stdout or result.stderr or "").splitlines()
    return lines[0].strip() if lines else "Installed"


def _extract_version_from_binary_name(path_or_name: str) -> str | None:
    name = Path(path_or_name).name
    match = re.match(r"php(\d+\.\d+)$", name)
    return match.group(1) if match else None


def discover_php_versions() -> list[PHPVersionInfo]:
    versions: set[str] = set(COMMON_PHP_VERSIONS)
    for path in Path('/usr/bin').glob('php[0-9].[0-9]'):
        version = _extract_version_from_binary_name(str(path))
        if version:
            versions.add(version)
    for socket in Path('/run/php').glob('php*-fpm.sock'):
        match = re.match(r"php(\d+\.\d+)-fpm\.sock", socket.name)
        if match:
            versions.add(match.group(1))

    discovered: list[PHPVersionInfo] = []
    for version in sorted(versions, key=lambda value: tuple(int(part) for part in value.split('.')), reverse=True):
        php_binary = f"php{version}"
        fpm_service = f"php{version}-fpm"
        fpm_socket = f"/run/php/php{version}-fpm.sock"
        cli_available = shutil.which(php_binary) is not None
        if not cli_available and version == default_php_version():
            # Some systems expose only `php` for the default version.
            cli_available = shutil.which('php') is not None
            if cli_available:
                php_binary = 'php'
        modules = _php_modules(php_binary) if cli_available else set()
        extensions = []
        for name, required_for in REQUIRED_EXTENSIONS:
            loaded = name.lower() in modules
            package_name = _package_for_extension(version, name)
            recommendation = "" if loaded else f"Install with: apt install -y {package_name} && systemctl restart {fpm_service}"
            extensions.append(PHPExtensionStatus(name=name, required_for=required_for, loaded=loaded, recommendation=recommendation))
        info = PHPVersionInfo(
            version=version,
            php_binary=php_binary,
            fpm_service=fpm_service,
            fpm_socket=fpm_socket,
            cli_available=cli_available,
            fpm_active=_systemctl_active(fpm_service),
            fpm_socket_exists=Path(fpm_socket).exists(),
            version_output=_php_version_output(php_binary) if cli_available else "Not installed",
            extensions=extensions,
        )
        if info.cli_available or info.fpm_active or info.fpm_socket_exists or version in {"8.4", "8.3", "8.2", "8.1"}:
            discovered.append(info)
    return discovered


def default_php_version() -> str:
    if shutil.which('php'):
        result = _run(['php', '-r', 'echo PHP_MAJOR_VERSION.".".PHP_MINOR_VERSION;'])
        if result and result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
    for version in COMMON_PHP_VERSIONS:
        if shutil.which(f'php{version}'):
            return version
    return '8.3'


def get_php_version_choices() -> list[tuple[str, str]]:
    versions = discover_php_versions()
    choices = []
    seen = set()
    for info in versions:
        if info.is_usable_for_sites:
            choices.append((info.version, f"PHP {info.version} ({info.fpm_service})"))
            seen.add(info.version)
    default = default_php_version()
    if default not in seen:
        choices.insert(0, (default, f"PHP {default} (default)"))
    return choices or [('8.3', 'PHP 8.3')]


def get_php_info(version: str | None) -> PHPVersionInfo | None:
    version = version or default_php_version()
    for info in discover_php_versions():
        if info.version == version:
            return info
    return None


def php_fpm_socket_for_version(version: str | None) -> str:
    version = version or default_php_version()
    info = get_php_info(version)
    if info and info.fpm_socket_exists:
        return info.fpm_socket
    return f"/run/php/php{version}-fpm.sock"


def php_fpm_service_for_version(version: str | None) -> str:
    version = version or default_php_version()
    return f"php{version}-fpm"


def _package_for_extension(version: str, extension: str) -> str:
    mapping = {
        'pdo_mysql': 'mysql',
        'mysqli': 'mysql',
        'mysqlnd': 'mysql',
        'Zend OPcache': 'opcache',
        'fileinfo': 'common',
    }
    suffix = mapping.get(extension, extension.lower().replace('zend ', '').replace(' ', '-'))
    return f"php{version}-{suffix}"
