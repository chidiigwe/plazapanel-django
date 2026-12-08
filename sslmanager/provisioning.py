import re
import shutil
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
from typing import Iterable, List

from django.conf import settings
from django.utils import timezone

from server.command_runner import ProvisioningDisabled, provisioning_enabled, run_approved_command, run_command
from websites.models import normalize_domain

from .models import SSLCertificate


class SSLProvisioningError(RuntimeError):
    pass


@dataclass
class SSLProvisioningReport:
    ok: bool
    output: str = ''
    error: str = ''


def ssl_provisioning_enabled() -> bool:
    return bool(getattr(settings, 'PLAZAPANEL_SSL_PROVISIONING_ENABLED', False))


def require_ssl_provisioning_enabled():
    if not provisioning_enabled():
        raise ProvisioningDisabled('Global provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True only in a safe LXD container or test VPS.')
    if not ssl_provisioning_enabled():
        raise ProvisioningDisabled('SSL provisioning is disabled. Set PLAZAPANEL_SSL_PROVISIONING_ENABLED=True only in a safe LXD container or test VPS.')


def _safe_domain(domain: str) -> str:
    normalized = normalize_domain(domain)
    if not normalized or '..' in normalized or '/' in normalized or '\\' in normalized:
        raise SSLProvisioningError('Unsafe domain value.')
    return normalized


def _safe_path(path: str | Path) -> Path:
    p = Path(path).resolve()
    if '..' in p.parts:
        raise SSLProvisioningError('Unsafe path value.')
    return p


def _certbot_email_args() -> List[str]:
    email = getattr(settings, 'PLAZAPANEL_CERTBOT_EMAIL', '').strip()
    if email:
        return ['--email', email]
    return ['--register-unsafely-without-email']


def _base_certbot_args() -> List[str]:
    args = ['certbot', 'certonly', '--webroot', '--non-interactive', '--agree-tos']
    args.extend(_certbot_email_args())
    if getattr(settings, 'PLAZAPANEL_CERTBOT_STAGING', False):
        args.append('--staging')
    return args


def _run_command(args: Iterable[str], *, timeout: int = 180) -> tuple[int, str, str]:
    """Run a controlled command list without shell=True.

    This function is intentionally private to the SSL provisioning module. It is
    only called after domains and paths have been validated and after the SSL
    provisioning flags have been enabled.
    """
    args = [str(a) for a in args]
    if not args or args[0] not in {'certbot'}:
        raise SSLProvisioningError('Command executable is not approved for SSL provisioning.')
    result = run_command(args, timeout=timeout, text=True)
    return result.returncode, result.stdout_text, result.stderr_text


def _certificate_paths(domain: str) -> tuple[Path, Path]:
    domain = _safe_domain(domain)
    live_dir = Path('/etc/letsencrypt/live') / domain
    return live_dir / 'fullchain.pem', live_dir / 'privkey.pem'


def _read_certificate_expiry(cert_path: Path):
    if not cert_path.exists():
        return None
    try:
        decoded = ssl._ssl._test_decode_cert(str(cert_path))  # noqa: SLF001 - standard-library helper for local cert inspection.
        not_after = decoded.get('notAfter')
        if not not_after:
            return None
        parsed = datetime.strptime(not_after, '%b %d %H:%M:%S %Y %Z').replace(tzinfo=dt_timezone.utc)
        return parsed.astimezone(timezone.get_current_timezone())
    except Exception:
        return None


def render_https_nginx_config(cert: SSLCertificate) -> str:
    website = cert.website
    domain = _safe_domain(cert.domain)
    root = _safe_path(website.document_root)
    cert_path, key_path = _certificate_paths(domain)

    php_block = ''
    index_line = 'index index.html index.htm;'
    if website.php_enabled:
        index_line = 'index index.php index.html index.htm;'
        php_block = '''
    location ~ \\.php$ {
        include snippets/fastcgi-php.conf;
        fastcgi_pass unix:/run/php/php-fpm.sock;
    }
'''

    http_block = f'''server {{
    listen 80;
    listen [::]:80;
    server_name {domain} www.{domain};
'''
    if cert.force_https:
        http_block += '    return 301 https://$host$request_uri;\n}\n'
    else:
        http_block += f'''    root {root};
    {index_line}

    location / {{
        try_files $uri $uri/ =404;
    }}
{php_block}}}
'''

    https_block = f'''
server {{
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name {domain} www.{domain};
    root {root};
    {index_line}

    ssl_certificate {cert_path};
    ssl_certificate_key {key_path};
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers off;

    access_log /var/log/nginx/{domain}.ssl.access.log;
    error_log /var/log/nginx/{domain}.ssl.error.log;

    location / {{
        try_files $uri $uri/ =404;
    }}
{php_block}}}
'''

    return '# Managed by PlazaPanel SSL. Do not edit manually unless you know what you are doing.\n' + http_block + https_block


def _write_nginx_ssl_config(cert: SSLCertificate, output: list[str]) -> None:
    website = cert.website
    if not getattr(settings, 'PLAZAPANEL_USE_NGINX', True):
        output.append('Nginx support is disabled in settings; no HTTPS config was written.')
        return
    if not website.nginx_config_path:
        available = Path(settings.PLAZAPANEL_NGINX_SITES_AVAILABLE) / f'plazapanel-{_safe_domain(cert.domain)}.conf'
        website.nginx_config_path = str(available)
    if not website.nginx_enabled_path:
        enabled = Path(settings.PLAZAPANEL_NGINX_SITES_ENABLED) / f'plazapanel-{_safe_domain(cert.domain)}.conf'
        website.nginx_enabled_path = str(enabled)

    available = Path(website.nginx_config_path)
    enabled = Path(website.nginx_enabled_path)
    available.parent.mkdir(parents=True, exist_ok=True)
    enabled.parent.mkdir(parents=True, exist_ok=True)
    available.write_text(render_https_nginx_config(cert), encoding='utf-8')
    output.append(f'Wrote HTTPS Nginx config {available}')
    if enabled.exists() or enabled.is_symlink():
        enabled.unlink()
    enabled.symlink_to(available)
    output.append(f'Enabled Nginx site {enabled}')

    test_result = run_approved_command('nginx_test')
    output.append(f'nginx -t return code: {test_result.returncode}')
    if test_result.stdout:
        output.append(test_result.stdout)
    if test_result.stderr:
        output.append(test_result.stderr)
    if not test_result.ok:
        raise SSLProvisioningError(test_result.stderr or 'Nginx configuration test failed.')

    if getattr(settings, 'PLAZAPANEL_NGINX_RELOAD_ENABLED', True):
        reload_result = run_approved_command('nginx_reload')
        output.append(f'nginx reload return code: {reload_result.returncode}')
        if reload_result.stdout:
            output.append(reload_result.stdout)
        if reload_result.stderr:
            output.append(reload_result.stderr)
        if not reload_result.ok:
            raise SSLProvisioningError(reload_result.stderr or 'Nginx reload failed.')

    website.nginx_config_path = str(available)
    website.nginx_enabled_path = str(enabled)
    website.ssl_enabled = True
    website.force_https = cert.force_https
    website.save(update_fields=['nginx_config_path', 'nginx_enabled_path', 'ssl_enabled', 'force_https', 'updated_at'])


def issue_certificate(cert: SSLCertificate) -> SSLProvisioningReport:
    try:
        require_ssl_provisioning_enabled()
        domain = _safe_domain(cert.domain)
        website = cert.website
        if not website.is_provisioned:
            raise SSLProvisioningError('Website must be provisioned on the server before issuing SSL.')
        webroot = _safe_path(website.document_root)
        if not webroot.exists():
            raise SSLProvisioningError(f'Website document root does not exist: {webroot}')
        if shutil.which('certbot') is None:
            raise SSLProvisioningError('certbot is not installed on this server.')

        output = []
        args = _base_certbot_args()
        args.extend(['-w', str(webroot), '-d', domain])
        if getattr(settings, 'PLAZAPANEL_CERTBOT_INCLUDE_WWW', True):
            args.extend(['-d', f'www.{domain}'])
        args.append('--keep-until-expiring')
        rc, stdout, stderr = _run_command(args)
        output.append('Ran approved Certbot webroot issuance command.')
        output.append(f'certbot return code: {rc}')
        if stdout:
            output.append(stdout)
        if stderr:
            output.append(stderr)
        if rc != 0:
            raise SSLProvisioningError(stderr or stdout or 'Certbot issuance failed.')

        cert_path, key_path = _certificate_paths(domain)
        expiry = _read_certificate_expiry(cert_path) or timezone.now() + timedelta(days=90)
        cert.status = SSLCertificate.Status.ACTIVE
        cert.issued_at = timezone.now()
        cert.expires_at = expiry
        cert.certificate_path = str(cert_path)
        cert.private_key_path = str(key_path)
        cert.last_checked_at = timezone.now()
        cert.last_error = ''
        cert.save(update_fields=['status', 'issued_at', 'expires_at', 'certificate_path', 'private_key_path', 'last_checked_at', 'last_error', 'updated_at'])
        _write_nginx_ssl_config(cert, output)
        return SSLProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        cert.status = SSLCertificate.Status.FAILED
        cert.last_checked_at = timezone.now()
        cert.last_error = str(exc)
        cert.save(update_fields=['status', 'last_checked_at', 'last_error', 'updated_at'])
        return SSLProvisioningReport(ok=False, error=str(exc))


def renew_certificate(cert: SSLCertificate) -> SSLProvisioningReport:
    try:
        require_ssl_provisioning_enabled()
        domain = _safe_domain(cert.domain)
        if shutil.which('certbot') is None:
            raise SSLProvisioningError('certbot is not installed on this server.')
        output = []
        args = ['certbot', 'renew', '--cert-name', domain, '--non-interactive']
        if getattr(settings, 'PLAZAPANEL_CERTBOT_STAGING', False):
            args.append('--staging')
        rc, stdout, stderr = _run_command(args, timeout=240)
        output.append('Ran approved Certbot renewal command.')
        output.append(f'certbot return code: {rc}')
        if stdout:
            output.append(stdout)
        if stderr:
            output.append(stderr)
        if rc != 0:
            raise SSLProvisioningError(stderr or stdout or 'Certbot renewal failed.')
        cert_path, key_path = _certificate_paths(domain)
        expiry = _read_certificate_expiry(cert_path) or timezone.now() + timedelta(days=90)
        cert.status = SSLCertificate.Status.ACTIVE
        cert.expires_at = expiry
        cert.certificate_path = str(cert_path)
        cert.private_key_path = str(key_path)
        cert.last_checked_at = timezone.now()
        cert.last_error = ''
        cert.save(update_fields=['status', 'expires_at', 'certificate_path', 'private_key_path', 'last_checked_at', 'last_error', 'updated_at'])
        _write_nginx_ssl_config(cert, output)
        return SSLProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        cert.status = SSLCertificate.Status.FAILED
        cert.last_checked_at = timezone.now()
        cert.last_error = str(exc)
        cert.save(update_fields=['status', 'last_checked_at', 'last_error', 'updated_at'])
        return SSLProvisioningReport(ok=False, error=str(exc))


def apply_force_https(cert: SSLCertificate, *, force_https: bool) -> SSLProvisioningReport:
    try:
        require_ssl_provisioning_enabled()
        cert.force_https = force_https
        cert.save(update_fields=['force_https', 'updated_at'])
        output = [f'Force HTTPS set to {force_https} for {cert.domain}.']
        if cert.status != SSLCertificate.Status.ACTIVE:
            cert.website.force_https = force_https
            cert.website.save(update_fields=['force_https', 'updated_at'])
            output.append('Certificate is not active yet, so only the PlazaPanel preference was updated.')
            return SSLProvisioningReport(ok=True, output='\n'.join(output))
        _write_nginx_ssl_config(cert, output)
        return SSLProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        cert.last_checked_at = timezone.now()
        cert.last_error = str(exc)
        cert.save(update_fields=['last_checked_at', 'last_error', 'updated_at'])
        return SSLProvisioningReport(ok=False, error=str(exc))
