import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from server.command_runner import ProvisioningDisabled, provisioning_enabled, run_approved_command

from .models import Website, normalize_domain
from server.php_versions import php_fpm_socket_for_version, php_fpm_service_for_version


class WebsiteProvisioningError(RuntimeError):
    pass


@dataclass
class ProvisioningReport:
    ok: bool
    output: str = ''
    error: str = ''


def _safe_domain(domain: str) -> str:
    normalized = normalize_domain(domain)
    if not normalized or '..' in normalized or '/' in normalized or '\\' in normalized:
        raise WebsiteProvisioningError('Unsafe domain value.')
    return normalized


def _safe_site_root(website: Website) -> Path:
    web_root = Path(settings.PLAZAPANEL_WEB_ROOT).resolve()
    domain = _safe_domain(website.domain)
    public_root = Path(website.document_root or f'{web_root}/{domain}/public_html').resolve()
    try:
        public_root.relative_to(web_root)
    except ValueError as exc:
        raise WebsiteProvisioningError(f'Document root must stay under {web_root}.') from exc
    if public_root.name != 'public_html':
        raise WebsiteProvisioningError('Document root must end in public_html for Phase 7 provisioning.')
    return public_root.parent


def _safe_document_root(website: Website) -> Path:
    """Validate any Nginx document root under PLAZAPANEL_WEB_ROOT.

    Static/PHP MVP provisioning creates public_html, but advanced managed apps
    such as Laravel use project/public as the web root.
    """
    web_root = Path(settings.PLAZAPANEL_WEB_ROOT).resolve()
    domain = _safe_domain(website.domain)
    document_root = Path(website.document_root or f'{web_root}/{domain}/public_html').resolve()
    try:
        document_root.relative_to(web_root)
    except ValueError as exc:
        raise WebsiteProvisioningError(f'Document root must stay under {web_root}.') from exc
    return document_root




def _site_base_dir(website: Website) -> Path:
    """Return /var/www/plazapanel/<domain> safely, independent of current document root."""
    web_root = Path(settings.PLAZAPANEL_WEB_ROOT).resolve()
    domain = _safe_domain(website.domain)
    base = (web_root / domain).resolve()
    try:
        base.relative_to(web_root)
    except ValueError as exc:
        raise WebsiteProvisioningError(f'Site base must stay under {web_root}.') from exc
    return base


def _suspended_root(website: Website) -> Path:
    return _site_base_dir(website) / 'suspended'


def _write_suspension_page(website: Website) -> Path:
    """Create a clean managed-hosting suspension/maintenance page."""
    root = _suspended_root(website)
    root.mkdir(parents=True, exist_ok=True)
    page = root / 'index.html'
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{website.domain} | Temporarily unavailable</title>
  <style>
    :root {{ color-scheme: dark; }}
    body {{ margin:0; min-height:100vh; display:grid; place-items:center; font-family:Inter,Arial,sans-serif; background:#020617; color:#e2e8f0; }}
    .card {{ width:min(720px, calc(100% - 40px)); border:1px solid rgba(255,255,255,.12); background:rgba(15,23,42,.82); border-radius:28px; padding:42px; box-shadow:0 30px 80px rgba(0,0,0,.35); }}
    .badge {{ display:inline-flex; border:1px solid rgba(251,191,36,.25); background:rgba(251,191,36,.10); color:#fde68a; border-radius:999px; padding:8px 14px; font-size:13px; font-weight:800; letter-spacing:.08em; text-transform:uppercase; }}
    h1 {{ font-size:clamp(32px, 5vw, 56px); line-height:1; margin:24px 0 14px; color:white; }}
    p {{ color:#cbd5e1; font-size:18px; line-height:1.7; }}
    .domain {{ margin-top:26px; padding:14px 18px; background:#020617; border:1px solid rgba(255,255,255,.10); border-radius:16px; color:#67e8f9; font-weight:800; overflow-wrap:anywhere; }}
    .footer {{ margin-top:26px; color:#64748b; font-size:14px; }}
  </style>
</head>
<body>
  <main class="card">
    <span class="badge">Managed hosting notice</span>
    <h1>Website temporarily unavailable</h1>
    <p>This website is currently suspended or under maintenance by the hosting administrator. No files have been deleted. Please contact the site owner or Website Plaza support for assistance.</p>
    <div class="domain">{website.domain}</div>
    <div class="footer">Served by PlazaPanel managed hosting.</div>
  </main>
</body>
</html>
"""
    page.write_text(html, encoding='utf-8')
    try:
        os.chmod(root, 0o755)
        os.chmod(page, 0o644)
    except PermissionError:
        pass
    return page

def _nginx_paths(website: Website):
    domain = _safe_domain(website.domain)
    filename = f'plazapanel-{domain}.conf'
    available = Path(settings.PLAZAPANEL_NGINX_SITES_AVAILABLE) / filename
    enabled = Path(settings.PLAZAPANEL_NGINX_SITES_ENABLED) / filename
    return available, enabled


def render_nginx_config(website: Website) -> str:
    domain = _safe_domain(website.domain)

    if website.is_suspended:
        suspended_root = _suspended_root(website).resolve()
        return f'''# Managed by PlazaPanel. Do not edit manually unless you know what you are doing.
# Site is currently suspended/maintenance mode. Original document root is preserved in PlazaPanel.
server {{
    listen 80;
    listen [::]:80;
    server_name {domain} www.{domain};
    root {suspended_root};
    index index.html;

    access_log /var/log/nginx/{domain}.access.log;
    error_log /var/log/nginx/{domain}.error.log;

    add_header X-PlazaPanel-Suspended "true" always;

    location / {{
        try_files /index.html =503;
    }}
}}
'''

    root = Path(website.document_root).resolve()
    php_block = ''
    index_line = 'index index.html index.htm;'
    if website.php_enabled:
        index_line = 'index index.php index.html index.htm;'
        php_socket = php_fpm_socket_for_version(getattr(website, 'php_version', '') or None)
        php_block = f'''
    location ~ \.php$ {{
        include snippets/fastcgi-php.conf;
        fastcgi_pass unix:{php_socket};
    }}
'''
    return f'''# Managed by PlazaPanel. Do not edit manually unless you know what you are doing.
server {{
    listen 80;
    listen [::]:80;
    server_name {domain} www.{domain};
    root {root};
    {index_line}

    access_log /var/log/nginx/{domain}.access.log;
    error_log /var/log/nginx/{domain}.error.log;

    location / {{
        try_files $uri $uri/ /index.php?$query_string;
    }}
{php_block}}}
'''


def provision_website(website: Website) -> ProvisioningReport:
    if not provisioning_enabled():
        raise ProvisioningDisabled('Provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env to run real actions.')

    site_root = _safe_site_root(website)
    public_html = site_root / 'public_html'
    logs_dir = site_root / 'logs'
    output = []

    try:
        public_html.mkdir(parents=True, exist_ok=True)
        logs_dir.mkdir(parents=True, exist_ok=True)
        output.append(f'Created/verified {public_html}')
        output.append(f'Created/verified {logs_dir}')

        index_file = public_html / 'index.html'
        if not index_file.exists():
            index_file.write_text(
                f'''<!doctype html>
<html><head><meta charset="utf-8"><title>{website.domain}</title></head>
<body style="font-family:Arial,sans-serif;padding:40px;background:#0f172a;color:#e2e8f0;">
<h1>{website.domain}</h1>
<p>This site was provisioned by PlazaPanel.</p>
</body></html>
''',
                encoding='utf-8',
            )
            output.append(f'Created default index file at {index_file}')

        if settings.PLAZAPANEL_USE_NGINX:
            available, enabled = _nginx_paths(website)
            available.parent.mkdir(parents=True, exist_ok=True)
            enabled.parent.mkdir(parents=True, exist_ok=True)
            available.write_text(render_nginx_config(website), encoding='utf-8')
            output.append(f'Wrote Nginx config {available}')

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
                raise WebsiteProvisioningError('Nginx configuration test failed.')

            if settings.PLAZAPANEL_NGINX_RELOAD_ENABLED:
                reload_result = run_approved_command('nginx_reload')
                output.append(f'nginx reload return code: {reload_result.returncode}')
                if reload_result.stdout:
                    output.append(reload_result.stdout)
                if reload_result.stderr:
                    output.append(reload_result.stderr)
                if not reload_result.ok:
                    raise WebsiteProvisioningError('Nginx reload failed.')

            website.nginx_config_path = str(available)
            website.nginx_enabled_path = str(enabled)

        website.is_provisioned = True
        website.provisioned_at = timezone.now()
        website.is_active = True
        website.is_suspended = False
        website.save(update_fields=['is_provisioned', 'provisioned_at', 'is_active', 'is_suspended', 'nginx_config_path', 'nginx_enabled_path', 'updated_at'])
        return ProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        return ProvisioningReport(ok=False, output='\n'.join(output), error=str(exc))


def regenerate_nginx_config(website: Website) -> ProvisioningReport:
    """Rewrite and reload the Nginx vhost for an existing website.

    This is used after changing runtime/PHP version details or after older
    PlazaPanel versions generated a generic PHP-FPM socket.
    """
    if not provisioning_enabled():
        raise ProvisioningDisabled('Provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env to run real actions.')
    output = []
    try:
        if not settings.PLAZAPANEL_USE_NGINX:
            raise WebsiteProvisioningError('Nginx provisioning is disabled in settings.')
        _safe_document_root(website)  # validates document root boundary; supports Laravel app/public
        available, enabled = _nginx_paths(website)
        available.parent.mkdir(parents=True, exist_ok=True)
        enabled.parent.mkdir(parents=True, exist_ok=True)
        available.write_text(render_nginx_config(website), encoding='utf-8')
        output.append(f'Regenerated Nginx config {available}')
        if website.php_enabled:
            socket = php_fpm_socket_for_version(getattr(website, 'php_version', '') or None)
            service = php_fpm_service_for_version(getattr(website, 'php_version', '') or None)
            output.append(f'Using PHP-FPM service {service}')
            output.append(f'Using PHP-FPM socket {socket}')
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
            raise WebsiteProvisioningError('Nginx configuration test failed.')
        if settings.PLAZAPANEL_NGINX_RELOAD_ENABLED:
            reload_result = run_approved_command('nginx_reload')
            output.append(f'nginx reload return code: {reload_result.returncode}')
            if reload_result.stdout:
                output.append(reload_result.stdout)
            if reload_result.stderr:
                output.append(reload_result.stderr)
            if not reload_result.ok:
                raise WebsiteProvisioningError('Nginx reload failed.')
        website.nginx_config_path = str(available)
        website.nginx_enabled_path = str(enabled)
        website.save(update_fields=['nginx_config_path', 'nginx_enabled_path', 'updated_at'])
        return ProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        return ProvisioningReport(ok=False, output='\n'.join(output), error=str(exc))


def disable_website_on_server(website: Website) -> ProvisioningReport:
    if not provisioning_enabled():
        raise ProvisioningDisabled('Provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env to run real actions.')
    output = []
    try:
        available, enabled = _nginx_paths(website)
        if enabled.exists() or enabled.is_symlink():
            enabled.unlink()
            output.append(f'Removed enabled Nginx symlink {enabled}')
        else:
            output.append('Nginx enabled symlink was not present.')
        if settings.PLAZAPANEL_USE_NGINX:
            test_result = run_approved_command('nginx_test')
            output.append(f'nginx -t return code: {test_result.returncode}')
            if not test_result.ok:
                raise WebsiteProvisioningError(test_result.stderr or 'Nginx configuration test failed.')
            if settings.PLAZAPANEL_NGINX_RELOAD_ENABLED:
                reload_result = run_approved_command('nginx_reload')
                output.append(f'nginx reload return code: {reload_result.returncode}')
                if not reload_result.ok:
                    raise WebsiteProvisioningError(reload_result.stderr or 'Nginx reload failed.')
        website.is_active = False
        website.save(update_fields=['is_active', 'updated_at'])
        return ProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        return ProvisioningReport(ok=False, output='\n'.join(output), error=str(exc))


def enable_website_on_server(website: Website) -> ProvisioningReport:
    # Re-provision safely; this recreates/enables config and leaves existing files in place.
    return provision_website(website)


def suspend_website_on_server(website: Website) -> ProvisioningReport:
    """Put a site into maintenance/suspended mode without deleting files or disabling DNS."""
    if not provisioning_enabled():
        raise ProvisioningDisabled('Provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env to run real actions.')
    output = []
    previous_suspended = website.is_suspended
    previous_active = website.is_active
    try:
        page = _write_suspension_page(website)
        output.append(f'Created/updated suspension page {page}')
        website.is_suspended = True
        website.is_active = False
        website.save(update_fields=['is_suspended', 'is_active', 'updated_at'])
        report = regenerate_nginx_config(website)
        if report.output:
            output.append(report.output)
        if not report.ok:
            website.is_suspended = previous_suspended
            website.is_active = previous_active
            website.save(update_fields=['is_suspended', 'is_active', 'updated_at'])
            raise WebsiteProvisioningError(report.error or 'Nginx regeneration failed during suspension.')
        output.append('Website is now serving the PlazaPanel suspension/maintenance page.')
        return ProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        return ProvisioningReport(ok=False, output='\n'.join(output), error=str(exc))


def unsuspend_website_on_server(website: Website) -> ProvisioningReport:
    """Restore the normal Nginx config for a suspended site."""
    if not provisioning_enabled():
        raise ProvisioningDisabled('Provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env to run real actions.')
    output = []
    previous_suspended = website.is_suspended
    previous_active = website.is_active
    try:
        website.is_suspended = False
        website.is_active = True
        website.save(update_fields=['is_suspended', 'is_active', 'updated_at'])
        report = regenerate_nginx_config(website)
        if report.output:
            output.append(report.output)
        if not report.ok:
            website.is_suspended = previous_suspended
            website.is_active = previous_active
            website.save(update_fields=['is_suspended', 'is_active', 'updated_at'])
            raise WebsiteProvisioningError(report.error or 'Nginx regeneration failed during unsuspension.')
        output.append('Website normal Nginx configuration was restored.')
        return ProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        return ProvisioningReport(ok=False, output='\n'.join(output), error=str(exc))


def delete_website_from_server(website: Website, *, remove_files: bool = False) -> ProvisioningReport:
    if not provisioning_enabled():
        raise ProvisioningDisabled('Provisioning is disabled. Set PLAZAPANEL_PROVISIONING_ENABLED=True in .env to run real actions.')
    output = []
    try:
        available, enabled = _nginx_paths(website)
        if enabled.exists() or enabled.is_symlink():
            enabled.unlink()
            output.append(f'Removed enabled Nginx symlink {enabled}')
        if available.exists():
            available.unlink()
            output.append(f'Removed Nginx config {available}')
        if settings.PLAZAPANEL_USE_NGINX:
            test_result = run_approved_command('nginx_test')
            output.append(f'nginx -t return code: {test_result.returncode}')
            if not test_result.ok:
                raise WebsiteProvisioningError(test_result.stderr or 'Nginx configuration test failed.')
            if settings.PLAZAPANEL_NGINX_RELOAD_ENABLED:
                reload_result = run_approved_command('nginx_reload')
                output.append(f'nginx reload return code: {reload_result.returncode}')
                if not reload_result.ok:
                    raise WebsiteProvisioningError(reload_result.stderr or 'Nginx reload failed.')
        if remove_files:
            site_root = _safe_site_root(website)
            if site_root.exists():
                shutil.rmtree(site_root)
                output.append(f'Removed site directory {site_root}')
        website.is_provisioned = False
        website.is_active = False
        website.nginx_config_path = ''
        website.nginx_enabled_path = ''
        website.save(update_fields=['is_provisioned', 'is_active', 'nginx_config_path', 'nginx_enabled_path', 'updated_at'])
        return ProvisioningReport(ok=True, output='\n'.join(output))
    except Exception as exc:
        return ProvisioningReport(ok=False, output='\n'.join(output), error=str(exc))
