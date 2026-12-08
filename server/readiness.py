"""Runtime readiness checks for PlazaPanel managed hosting.

These checks are read-only. They inspect whether common hosting runtimes,
extensions, and command-line tools are available on the current VPS/container.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import shutil
import subprocess
from typing import Iterable, List, Optional


@dataclass
class ReadinessCheck:
    name: str
    status: str
    detail: str
    recommendation: str = ""
    command: str = ""
    required_for: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ready"

    @property
    def warning(self) -> bool:
        return self.status == "warning"

    @property
    def missing(self) -> bool:
        return self.status == "missing"

    @property
    def badge_class(self) -> str:
        if self.ok:
            return "border-emerald-400/20 bg-emerald-400/10 text-emerald-200"
        if self.warning:
            return "border-amber-300/20 bg-amber-300/10 text-amber-100"
        return "border-red-400/20 bg-red-400/10 text-red-200"


@dataclass
class ReadinessGroup:
    title: str
    subtitle: str
    checks: List[ReadinessCheck] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.checks)

    @property
    def ready_count(self) -> int:
        return sum(1 for check in self.checks if check.ok)

    @property
    def missing_count(self) -> int:
        return sum(1 for check in self.checks if check.missing)

    @property
    def warning_count(self) -> int:
        return sum(1 for check in self.checks if check.warning)

    @property
    def percent_ready(self) -> int:
        if not self.total:
            return 0
        return round((self.ready_count / self.total) * 100)


def _run_command(args: Iterable[str], timeout: int = 5) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            list(args),
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def command_exists(command: str) -> bool:
    return shutil.which(command) is not None


def command_version(command: str, version_args: Optional[list[str]] = None) -> str:
    if not command_exists(command):
        return ""
    args = [command] + (version_args or ["--version"])
    result = _run_command(args)
    if not result:
        return "Installed, version unavailable"
    output = (result.stdout or result.stderr or "").strip().splitlines()
    return output[0] if output else "Installed"


def check_command(name: str, command: str, *, required_for: str, recommendation: str, version_args: Optional[list[str]] = None) -> ReadinessCheck:
    if command_exists(command):
        return ReadinessCheck(
            name=name,
            status="ready",
            detail=command_version(command, version_args),
            command=command,
            required_for=required_for,
        )
    return ReadinessCheck(
        name=name,
        status="missing",
        detail=f"{command} was not found in PATH.",
        recommendation=recommendation,
        command=command,
        required_for=required_for,
    )


def php_module_loaded(module: str) -> bool:
    if not command_exists("php"):
        return False
    result = _run_command(["php", "-m"])
    if not result or result.returncode != 0:
        return False
    modules = {line.strip().lower() for line in result.stdout.splitlines()}
    return module.lower() in modules


def check_php_extension(module: str, package: str, required_for: str) -> ReadinessCheck:
    if php_module_loaded(module):
        return ReadinessCheck(
            name=module,
            status="ready",
            detail=f"PHP extension {module} is loaded.",
            required_for=required_for,
        )
    return ReadinessCheck(
        name=module,
        status="missing",
        detail=f"PHP extension {module} is not loaded.",
        recommendation=f"Install with: apt install -y {package} && systemctl restart php8.3-fpm",
        required_for=required_for,
    )


def service_active(unit: str) -> bool:
    if not command_exists("systemctl"):
        return False
    result = _run_command(["systemctl", "is-active", unit])
    return bool(result and result.returncode == 0 and result.stdout.strip() == "active")


def check_service(name: str, unit: str, required_for: str, recommendation: str) -> ReadinessCheck:
    if service_active(unit):
        return ReadinessCheck(name=name, status="ready", detail=f"{unit} is active.", command=f"systemctl is-active {unit}", required_for=required_for)
    return ReadinessCheck(name=name, status="missing", detail=f"{unit} is not active or not installed.", recommendation=recommendation, command=f"systemctl is-active {unit}", required_for=required_for)


def build_runtime_readiness() -> list[ReadinessGroup]:
    php_checks = [
        check_command("PHP CLI", "php", required_for="PHP sites, WordPress, Laravel", recommendation="Install with: apt install -y php8.3-cli", version_args=["-v"]),
        check_service("PHP-FPM", "php8.3-fpm", required_for="PHP websites", recommendation="Install with: apt install -y php8.3-fpm"),
        check_php_extension("pdo_mysql", "php8.3-mysql", "WordPress, Laravel, database-backed PHP sites"),
        check_php_extension("mysqli", "php8.3-mysql", "WordPress and legacy PHP apps"),
        check_php_extension("mysqlnd", "php8.3-mysql", "PHP MySQL native driver"),
        check_php_extension("curl", "php8.3-curl", "WordPress updates, API calls"),
        check_php_extension("mbstring", "php8.3-mbstring", "Laravel, modern PHP apps"),
        check_php_extension("xml", "php8.3-xml", "Composer apps, XML processing"),
        check_php_extension("zip", "php8.3-zip", "Plugin/theme installs and archive handling"),
        check_php_extension("gd", "php8.3-gd", "Image processing"),
        check_php_extension("intl", "php8.3-intl", "Internationalization"),
        check_php_extension("Zend OPcache", "php8.3-opcache", "PHP performance"),
        check_php_extension("fileinfo", "php8.3-common", "Upload/file MIME detection"),
        check_command("Composer", "composer", required_for="Laravel, CodeIgniter, Symfony, custom Composer apps", recommendation="Install with: apt install -y composer"),
    ]

    python_checks = [
        check_command("Python 3", "python3", required_for="Django, Flask, FastAPI", recommendation="Install with: apt install -y python3", version_args=["--version"]),
        check_command("pip", "pip3", required_for="Python package installation", recommendation="Install with: apt install -y python3-pip", version_args=["--version"]),
        check_command("venv", "python3", required_for="Python virtual environments", recommendation="Install with: apt install -y python3-venv", version_args=["-m", "venv", "--help"]),
        check_command("Gunicorn", "gunicorn", required_for="Django/Flask WSGI apps", recommendation="Install globally or per-app with: pip install gunicorn", version_args=["--version"]),
        check_command("Uvicorn", "uvicorn", required_for="FastAPI/ASGI apps", recommendation="Install per-app with: pip install uvicorn", version_args=["--version"]),
    ]

    node_checks = [
        check_command("Node.js", "node", required_for="Node.js apps", recommendation="Install Node.js LTS before enabling Node hosting", version_args=["--version"]),
        check_command("npm", "npm", required_for="Node.js package installation", recommendation="Install npm with Node.js", version_args=["--version"]),
        check_command("PM2", "pm2", required_for="Node process management later", recommendation="Install later with: npm install -g pm2", version_args=["--version"]),
    ]

    database_checks = [
        check_service("MariaDB", "mariadb", required_for="Database-backed sites", recommendation="Install with: apt install -y mariadb-server"),
        check_command("mysql client", "mysql", required_for="Database provisioning", recommendation="Install with: apt install -y mariadb-client", version_args=["--version"]),
        check_command("mysqldump", "mysqldump", required_for="Database backups", recommendation="Install with: apt install -y mariadb-client", version_args=["--version"]),
    ]

    server_checks = [
        check_service("Nginx", "nginx", required_for="Website hosting", recommendation="Install with: apt install -y nginx"),
        check_command("nginx", "nginx", required_for="Nginx config tests/reloads", recommendation="Install with: apt install -y nginx", version_args=["-v"]),
        check_command("Certbot", "certbot", required_for="Let's Encrypt SSL when PlazaPanel manages SSL", recommendation="Install with: apt install -y certbot python3-certbot-nginx", version_args=["--version"]),
        check_command("unzip", "unzip", required_for="ZIP deployment tools", recommendation="Install with: apt install -y unzip", version_args=["-v"]),
        check_command("tar", "tar", required_for="Backups and archives", recommendation="Install with: apt install -y tar", version_args=["--version"]),
        check_command("systemctl", "systemctl", required_for="Service status and production management", recommendation="systemctl is normally provided by systemd", version_args=["--version"]),
    ]

    return [
        ReadinessGroup("PHP Runtime", "Plain PHP, WordPress, Joomla, Drupal, Laravel, CodeIgniter, and Composer apps.", php_checks),
        ReadinessGroup("Python Runtime", "Django, Flask, FastAPI, and generic WSGI/ASGI apps.", python_checks),
        ReadinessGroup("Node.js Runtime", "Node.js support is planned for later phases.", node_checks),
        ReadinessGroup("Database Tools", "MariaDB provisioning, credentials, and database backups.", database_checks),
        ReadinessGroup("Server Tools", "Nginx, SSL, deployment archives, backups, and service management.", server_checks),
    ]


def summarize_readiness(groups: list[ReadinessGroup]) -> dict[str, int]:
    total = sum(group.total for group in groups)
    ready = sum(group.ready_count for group in groups)
    missing = sum(group.missing_count for group in groups)
    warning = sum(group.warning_count for group in groups)
    return {
        "total": total,
        "ready": ready,
        "missing": missing,
        "warning": warning,
        "percent_ready": round((ready / total) * 100) if total else 0,
    }
