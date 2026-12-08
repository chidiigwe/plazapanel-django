from pathlib import Path
import re
import shutil
import subprocess

from websites.php_versions import php_fpm_socket, safe_php_version, validate_php_version_or_error

NGINX_DIRS = [Path("/etc/nginx/sites-available"), Path("/etc/nginx/sites-enabled")]


class PhpVhostError(Exception):
    pass


def find_vhost_files(domain):
    domain = str(domain).strip()
    candidates = [
        domain,
        domain.replace(".", "_"),
        domain.replace(".", "-"),
        f"{domain}.conf",
        f"plazapanel-{domain}",
        f"plazapanel-{domain}.conf",
    ]
    found = []
    for root in NGINX_DIRS:
        if not root.exists():
            continue
        for path in root.iterdir():
            if not path.is_file() and not path.is_symlink():
                continue
            try:
                text = path.read_text(errors="ignore")
            except Exception:
                text = ""
            if any(c in path.name for c in candidates) or domain in text:
                if path not in found:
                    found.append(path)
    return found


def selected_socket_for_website(website):
    version = safe_php_version(getattr(website, "php_version", None))
    ok, detail = validate_php_version_or_error(version)
    if not ok:
        raise PhpVhostError(detail)
    return php_fpm_socket(version)


def replace_php_socket_in_text(text, socket):
    pattern = r"fastcgi_pass\s+unix:/run/php/php\d+\.\d+-fpm\.sock;"
    replacement = f"fastcgi_pass unix:{socket};"
    return re.subn(pattern, replacement, text)


def test_and_reload_nginx():
    nginx = shutil.which("nginx")
    systemctl = shutil.which("systemctl")
    if not nginx:
        return False, "nginx binary not found"
    if not systemctl:
        return False, "systemctl binary not found"

    test = subprocess.run([nginx, "-t"], capture_output=True, text=True)
    output = ((test.stdout or "") + (test.stderr or "")).strip()
    if test.returncode != 0:
        return False, output

    reload_result = subprocess.run([systemctl, "reload", "nginx"], capture_output=True, text=True)
    reload_output = ((reload_result.stdout or "") + (reload_result.stderr or "")).strip()
    if reload_result.returncode != 0:
        return False, reload_output

    return True, "nginx config valid and nginx reloaded"


def apply_php_version_to_vhost(website, dry_run=False):
    domain = getattr(website, "domain", None)
    if not domain:
        raise PhpVhostError("Website has no domain.")

    socket = selected_socket_for_website(website)
    files = find_vhost_files(domain)
    if not files:
        raise PhpVhostError(f"No Nginx vhost file found for domain: {domain}")

    changed = []
    inspected = []

    for path in files:
        try:
            text = path.read_text(errors="ignore")
        except Exception as exc:
            inspected.append(f"{path}: unreadable: {exc}")
            continue

        if "fastcgi_pass" not in text:
            inspected.append(f"{path}: no fastcgi_pass found")
            continue

        new_text, count = replace_php_socket_in_text(text, socket)
        inspected.append(f"{path}: replacements={count}")

        if count and new_text != text:
            changed.append(str(path))
            if not dry_run:
                backup = path.with_suffix(path.suffix + ".phase53.bak")
                try:
                    backup.write_text(text)
                except Exception:
                    pass
                path.write_text(new_text)

    if dry_run:
        return {"domain": domain, "socket": socket, "changed": changed, "inspected": inspected, "nginx_reloaded": False, "message": "Dry run completed."}

    if changed:
        ok, detail = test_and_reload_nginx()
        if not ok:
            raise PhpVhostError(detail)
        message = detail
    else:
        message = "No vhost files required changes."

    return {"domain": domain, "socket": socket, "changed": changed, "inspected": inspected, "nginx_reloaded": bool(changed), "message": message}


def extract_php_socket_from_vhost(domain):
    sockets = []
    pattern = re.compile(r"fastcgi_pass\s+unix:(/run/php/php\d+\.\d+-fpm\.sock);")
    for path in find_vhost_files(domain):
        try:
            text = path.read_text(errors="ignore")
        except Exception:
            continue
        sockets.extend(pattern.findall(text))
    return sorted(set(sockets))
