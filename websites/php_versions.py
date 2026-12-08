from pathlib import Path
import re
import shutil
import subprocess

DEFAULT_PHP_VERSION = "8.3"
SUPPORTED_PHP_VERSIONS = ["8.1", "8.2", "8.3", "8.4"]
PHP_RUN_DIR = Path("/run/php")


def normalize_php_version(version):
    if not version:
        return DEFAULT_PHP_VERSION
    match = re.search(r"(\d+\.\d+)", str(version))
    return match.group(1) if match else DEFAULT_PHP_VERSION


def php_fpm_socket(version):
    version = normalize_php_version(version)
    return f"/run/php/php{version}-fpm.sock"


def is_php_version_installed(version):
    return Path(php_fpm_socket(version)).exists()


def installed_php_versions():
    found = []
    if PHP_RUN_DIR.exists():
        for path in PHP_RUN_DIR.glob("php*-fpm.sock"):
            match = re.search(r"php(\d+\.\d+)-fpm\.sock$", path.name)
            if match:
                found.append(match.group(1))
    return sorted(set(found))


def php_version_choices(include_uninstalled=False):
    installed = set(installed_php_versions())
    choices = []
    for version in SUPPORTED_PHP_VERSIONS:
        if include_uninstalled or version in installed:
            label = f"PHP {version}" if version in installed else f"PHP {version} — not installed"
            choices.append((version, label))
    return choices or [(DEFAULT_PHP_VERSION, f"PHP {DEFAULT_PHP_VERSION}")]


def safe_php_version(version):
    version = normalize_php_version(version)
    if is_php_version_installed(version):
        return version
    if is_php_version_installed(DEFAULT_PHP_VERSION):
        return DEFAULT_PHP_VERSION
    detected = installed_php_versions()
    return detected[0] if detected else DEFAULT_PHP_VERSION


def validate_php_version_or_error(version):
    version = normalize_php_version(version)
    socket = php_fpm_socket(version)
    if Path(socket).exists():
        return True, socket
    return False, f"PHP-FPM socket not found: {socket}"


def replace_php_socket(config_text, version):
    socket = php_fpm_socket(safe_php_version(version))
    return re.sub(r"unix:/run/php/php\d+\.\d+-fpm\.sock", f"unix:{socket}", config_text)


def reload_nginx_if_valid():
    nginx = shutil.which("nginx")
    systemctl = shutil.which("systemctl")
    if not nginx:
        return False, "nginx binary not found"
    if not systemctl:
        return False, "systemctl binary not found"
    test = subprocess.run([nginx, "-t"], capture_output=True, text=True)
    output = (test.stdout or "") + (test.stderr or "")
    if test.returncode != 0:
        return False, output.strip()
    reload_result = subprocess.run([systemctl, "reload", "nginx"], capture_output=True, text=True)
    reload_output = (reload_result.stdout or "") + (reload_result.stderr or "")
    if reload_result.returncode != 0:
        return False, reload_output.strip()
    return True, "nginx config valid and nginx reloaded"
