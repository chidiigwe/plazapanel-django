"""Local hosting executor. Web requests queue work; only the system worker provisions."""
import fcntl
import hashlib
import json
import os
import pwd
import re
import secrets
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from websites.models import Website
from .archives import DeployError, copy_staged_tree, extract_package
from .forms import MODULE, parse_environment
from .models import Deployment

ROOT = Path('/srv/plazapanel-apps')

RUNUSER = shutil.which('runuser') or '/usr/sbin/runuser'


def run(args, *, user=None, cwd=None, env=None, timeout=900):
    if user:
        args = [RUNUSER, '-u', user, '--', *map(str, args)]
    result = subprocess.run(list(map(str, args)), cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        # Application output can contain credentials: retain only in a root-only log.
        private_log = Path('/var/log/plazapanel-deploy-worker.log')
        fd = os.open(private_log, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'w') as handle:
            handle.write('\nCommand failure: ' + str(args[0]) + '\n' + result.stdout + '\n' + result.stderr)
        raise DeployError(f'{Path(str(args[0])).name} failed (exit {result.returncode}). Root can inspect /var/log/plazapanel-deploy-worker.log for private diagnostics.')
    if args[0] == 'nginx' and 'conflicting server name' in result.stderr:
        raise DeployError('Nginx reports a duplicate server name. Resolve the existing vhost first.')
    return result.stdout


def paths(site):
    base = ROOT / f'site-{site.pk}'
    return base, f'ppapp{site.pk}', f'plazapanel-app-{site.pk}'


def record(job, text):
    job.log += text + '\n'
    job.save(update_fields=['log'])


def replace_link(link, target):
    temporary = link.with_name(link.name + '.next')
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(target)
    temporary.replace(link)


def healthcheck(socket, domain):
    # curl supports Unix sockets without exposing application ports.
    for attempt in range(15):
        result = subprocess.run(['curl', '--silent', '--output', '/dev/null', '--write-out', '%{http_code}',
            '--max-time', '2', '-H', f'Host: {domain}', f'http://127.0.0.1:{socket}/'], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.isdigit() and 200 <= int(result.stdout) < 400:
            return
        time.sleep(1)
    raise DeployError('Application health check failed: / must return HTTP 200–399. Previous release will be restored where available.')


def provision_site_base(site):
    """Create the site's root, per-site user and working directories.

    Runs when a website is created (via the queue sweep in process_queue)
    so the owner can stage files with the file manager before the first
    deploy, and again at deploy time. Idempotent. The recursive ownership
    pass runs only when the base is first created; later runs are cheap
    top-level touch-ups, so a redeploy no longer walks the whole shared
    tree (database, media and all) just to start.
    """
    base, user, _service = paths(site)
    fresh = not base.is_dir()
    try:
        pwd.getpwnam(user)
    except KeyError:
        run(['useradd', '--system', '--user-group', '--home-dir', str(base), '--shell', '/usr/sbin/nologin', user])
    base.mkdir(parents=True, exist_ok=True)
    base.chmod(0o755)
    for directory in ['releases', 'shared', 'shared/static', 'shared/media', 'shared/data', 'staging', 'venvs']:
        (base / directory).mkdir(parents=True, exist_ok=True)
    if fresh:
        run(['chown', '-R', f'{user}:{user}', base / 'shared', base / 'staging'])
        run(['chmod', '-R', 'u=rwX,g=rX,o=', base / 'shared', base / 'staging'])
    run(['chown', f'{user}:{user}', base / 'shared', base / 'staging', base / 'venvs'])
    return base, user


def provision_sweep():
    """Provision base + user for Django websites that do not have them yet."""
    for site in Website.objects.filter(runtime='python', app_template='django'):
        if not (ROOT / f'site-{site.pk}' / 'staging').is_dir():
            try:
                provision_site_base(site)
            except Exception:
                continue


def _try(args):
    """Run a teardown command, tolerating partially-removed state."""
    subprocess.run(list(map(str, args)), capture_output=True, text=True, timeout=300)


def teardown_site(pk):
    """Remove every artefact of a Django-pipeline website.

    Stops and removes the app service and its unit, removes the Nginx
    vhost, deletes the panel records (deployments first: their foreign
    key protects the website), removes the whole site tree under
    /srv/plazapanel-apps (releases, staging, shared data, saved virtual
    environments) and finally the per-site Linux user. Panel backups are
    whole-panel archives and are deliberately not touched.
    """
    base, user, service = paths(type('S', (), {'pk': pk})())
    site = Website.objects.filter(pk=pk).first()
    _try(['systemctl', 'stop', service])
    _try(['systemctl', 'disable', service])
    (Path('/etc/systemd/system') / f'{service}.service').unlink(missing_ok=True)
    _try(['systemctl', 'daemon-reload'])
    nginx_path = Path(settings.PLAZAPANEL_NGINX_SITES_AVAILABLE) / f'{service}.conf'
    enabled = Path(settings.PLAZAPANEL_NGINX_SITES_ENABLED) / nginx_path.name
    enabled.unlink(missing_ok=True)
    nginx_path.unlink(missing_ok=True)
    if site is not None:
        for extra in [site.nginx_config_path, site.nginx_enabled_path]:
            if extra and Path(extra) != nginx_path:
                Path(extra).unlink(missing_ok=True)
    _try(['nginx', '-t'])
    _try(['systemctl', 'reload', 'nginx'])
    queue = Path(settings.PLAZAPANEL_DJANGO_QUEUE)
    if site is not None:
        for job in site.django_deployments.all():
            shutil.rmtree(queue / str(job.pk), ignore_errors=True)
        with transaction.atomic():
            site.django_deployments.all().delete()
            site.delete()
    shutil.rmtree(base, ignore_errors=True)
    _try(['userdel', user])


def process_teardowns():
    queue = Path(settings.PLAZAPANEL_DJANGO_QUEUE)
    for request_file in sorted(queue.glob('teardown-*.json')):
        if request_file.suffix != '.json' or request_file.stem.endswith('.failed'):
            continue
        try:
            payload = json.loads(request_file.read_text())
            teardown_site(int(payload['pk']))
        except Exception:
            request_file.rename(queue / (request_file.stem + '.failed.json'))
        else:
            request_file.unlink(missing_ok=True)


def execute(job):
    site = job.website
    if not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', site.domain):
        raise DeployError('Invalid website domain.')
    base, user, service = paths(site)
    current, previous = base / 'current', base / 'previous'
    socket = 20000 + site.pk
    if socket > 60000:
        raise DeployError('Application port range exhausted.')
    if job.action == 'logs':
        output = run(['journalctl', '-u', service, '-n', '80', '--no-pager'])
        env_file = base / 'shared/environment.json'
        if env_file.exists():
            for key, value in json.loads(env_file.read_text()).items():
                if any(word in key for word in ['SECRET', 'PASSWORD', 'TOKEN', 'KEY']) and len(value) >= 4:
                    output = output.replace(value, '[redacted]')
        record(job, output[-20000:])
        return
    if job.action == 'restart':
        if not current.is_symlink():
            raise DeployError('Deploy an application before restarting it.')
        run(['systemctl', 'restart', service])
        healthcheck(socket, site.domain)
        record(job, 'Application restarted and health check passed.')
        return
    if job.action == 'rollback':
        if not previous.is_symlink() or not previous.resolve().is_dir():
            raise DeployError('No previous release is available.')
        old, target = current.resolve(), previous.resolve()
        replace_link(current, target)
        try:
            run(['systemctl', 'restart', service])
            healthcheck(socket, site.domain)
        except Exception:
            replace_link(current, old)
            run(['systemctl', 'restart', service])
            raise
        replace_link(previous, old)
        record(job, 'Previous code release restored. Database migrations were not reversed.')
        return
    if site.runtime != 'python' or site.app_template != 'django':
        raise DeployError('Website must use Python runtime and Django framework.')
    if job.python_version not in {'3.11', '3.12', '3.13'} or not MODULE.fullmatch(job.settings_module) or not job.wsgi_module.endswith(':application') or not MODULE.fullmatch(job.wsgi_module.split(':')[0]):
        raise DeployError('Invalid runtime configuration.')
    python = shutil.which(f'python{job.python_version}')
    if not python:
        raise DeployError(f'Python {job.python_version} is not installed on the hosting container.')
    provision_site_base(site)
    folder = Path(settings.PLAZAPANEL_DJANGO_QUEUE) / str(job.pk)
    release = base / 'releases' / str(job.pk)
    report = []
    if (folder / 'package.zip').exists():
        source = extract_package(folder / 'package.zip', release, report=report)
        origin = 'ZIP validated and extracted into a new private release.'
    else:
        source = copy_staged_tree(base / 'staging', release, report=report)
        origin = 'Staged files copied into a new private release.'
    for line in report:
        record(job, line)
    record(job, origin)
    env_path = base / 'shared' / 'environment.json'
    environment = json.loads(env_path.read_text()) if env_path.exists() else {}
    incoming = json.loads((folder / 'environment.json').read_text())
    # Validate again at the privilege boundary.
    environment.update(parse_environment('\n'.join(f'{k}={v}' for k, v in incoming.items())))
    environment.setdefault('SECRET_KEY', secrets.token_urlsafe(48))
    environment.update({'DEBUG': 'False', 'ALLOWED_HOSTS': site.domain,
        'PLAZAPANEL_ORIGINAL_SETTINGS': job.settings_module, 'DJANGO_SETTINGS_MODULE': 'plazapanel_runtime_settings',
        'PLAZAPANEL_STATIC_ROOT': str(base / 'shared/static'), 'PLAZAPANEL_MEDIA_ROOT': str(base / 'shared/media'),
        'PLAZAPANEL_DATA_ROOT': str(base / 'shared/data')})
    candidate_env = release / 'environment.json'
    candidate_env.write_text(json.dumps(environment))
    candidate_env.chmod(0o640)
    wrapper = '''import os, importlib\n_original = importlib.import_module(os.environ['PLAZAPANEL_ORIGINAL_SETTINGS'])\nglobals().update({k: getattr(_original, k) for k in dir(_original) if k.isupper()})\nDEBUG = False\nSECRET_KEY = os.environ['SECRET_KEY']\nALLOWED_HOSTS = os.environ['ALLOWED_HOSTS'].split(',')\nSTATIC_ROOT = os.environ['PLAZAPANEL_STATIC_ROOT']\nMEDIA_ROOT = os.environ['PLAZAPANEL_MEDIA_ROOT']\nSTATIC_URL = '/static/'\nMEDIA_URL = '/media/'\nif DATABASES['default']['ENGINE'] == 'django.db.backends.sqlite3':\n    DATABASES['default']['NAME'] = os.path.join(os.environ['PLAZAPANEL_DATA_ROOT'], 'db.sqlite3')\n'''
    (source / 'plazapanel_runtime_settings.py').write_text(wrapper)
    # Root owns releases after setup. Install hooks/manage.py run only as this site's user.
    run(['chown', '-R', f'{user}:{user}', release])
    run(['chmod', '-R', 'u=rwX,g=rX,o=', release])
    child_env = {'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': str(base / 'shared'), 'LANG': 'C.UTF-8', **environment}
    requirements = source / 'requirements.txt'
    digest = hashlib.sha256(requirements.read_bytes() + b'\n' + job.python_version.encode()).hexdigest()[:16]
    store = base / 'venvs' / f'{job.python_version}-{digest}'
    venv = release / 'venv'
    if (store / '.complete').is_file():
        venv.symlink_to(store)
        record(job, 'Requirements unchanged — reusing the existing virtual environment (venv creation and pip install skipped).')
    else:
        if store.exists():
            shutil.rmtree(store)
        run([python, '-m', 'venv', store], user=user, env=child_env)
        record(job, 'Virtual environment created. Installing project requirements and Gunicorn.')
        run([store / 'bin/python', '-m', 'pip', 'install', '--disable-pip-version-check', '-r', requirements, 'gunicorn'], user=user, cwd=source, env=child_env)
        run(['touch', store / '.complete'], user=user, env=child_env)
        venv.symlink_to(store)
    for command in [['check'], *([['migrate', '--noinput']] if job.run_migrations else []), ['collectstatic', '--noinput']]:
        run([venv / 'bin/python', 'manage.py', *command], user=user, cwd=source, env=child_env)
        record(job, f'Django {command[0]} completed.')
    relative_source = source.relative_to(release)
    launcher = release / 'launch.py'
    launcher.write_text('import os,json\nfrom pathlib import Path\np=Path(__file__).resolve().parent\nos.environ.update(json.loads((p/"environment.json").read_text()))\nos.execv(str(p/"venv/bin/gunicorn"), [str(p/"venv/bin/gunicorn"), '+repr(job.wsgi_module)+', "--chdir", str(p/'+repr(str(relative_source))+'), "--bind", '+repr('127.0.0.1:' + str(socket))+', "--workers", "2", "--timeout", "120", "--access-logfile", "-"])\n')
    run(['chown', '-R', f'root:{user}', release])
    run(['chmod', '-R', 'u=rwX,g=rX,o=', release])
    # App user must be able to traverse releases/read source and venv; no writes to code.
    for public in [base / 'shared', base / 'shared/static', base / 'shared/media']:
        public.chmod(0o755)
    # Media files are written by the app service under a restrictive
    # umask, so they are made web-readable here. Collected static files
    # are written by this worker (umask 022) already web-readable.
    run(['chmod', '-R', 'o=rX', base / 'shared/media'])
    service_path = Path('/etc/systemd/system') / (service + '.service')
    nginx_path = Path(settings.PLAZAPANEL_NGINX_SITES_AVAILABLE) / (service + '.conf')
    enabled = Path(settings.PLAZAPANEL_NGINX_SITES_ENABLED) / nginx_path.name
    unit = f'''[Unit]\nDescription=Django application {site.domain}\nAfter=network.target\n[Service]\nUser={user}\nGroup={user}\nWorkingDirectory={current}\nExecStart={python} {current}/launch.py\nRuntimeDirectory={service}\nRuntimeDirectoryMode=0750\nUMask=0007\nRestart=on-failure\nRestartSec=3\nNoNewPrivileges=true\nPrivateTmp=true\nProtectSystem=strict\nProtectHome=true\nReadWritePaths={base}/shared /run/{service}\n[Install]\nWantedBy=multi-user.target\n'''
    # Existing static/PHP vhosts for this domain would conflict; require deliberate removal.
    if site.nginx_config_path and Path(site.nginx_config_path).exists() and Path(site.nginx_config_path) != nginx_path:
        raise DeployError('An existing static/PHP vhost is registered for this site. Remove/disable it before deploying Django.')
    nginx = f'''server {{\n listen 80;\n server_name {site.domain};\n client_max_body_size 75M;\n location /static/ {{ alias {base}/shared/static/; }}\n location /media/ {{ alias {base}/shared/media/; }}\n location ~ /\\. {{ deny all; }}\n location / {{\n proxy_set_header Host $host;\n proxy_set_header X-Real-IP $remote_addr;\n proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n proxy_set_header X-Forwarded-Proto $scheme;\n proxy_pass http://127.0.0.1:{socket};\n }}\n}}\n'''
    old = current.resolve() if current.is_symlink() else None
    old_unit = service_path.read_bytes() if service_path.exists() else None
    old_nginx = nginx_path.read_bytes() if nginx_path.exists() else None
    had_link = enabled.is_symlink()
    unit_changed = old_unit != unit.encode()
    nginx_changed = old_nginx != nginx.encode()
    web_changed = nginx_changed or not had_link
    try:
        if unit_changed:
            service_path.write_text(unit)
        if nginx_changed:
            nginx_path.write_text(nginx)
        if not enabled.exists():
            enabled.symlink_to(nginx_path)
        if web_changed:
            run(['nginx', '-t'])
        replace_link(current, release)
        if unit_changed:
            run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'enable', service])
        run(['systemctl', 'restart', service])
        healthcheck(socket, site.domain)
        if web_changed:
            run(['systemctl', 'reload', 'nginx'])
    except Exception:
        if old:
            replace_link(current, old)
        else:
            current.unlink(missing_ok=True)
            run(['systemctl', 'stop', service])
        for path, content in [(service_path, old_unit), (nginx_path, old_nginx)]:
            if content is None:
                path.unlink(missing_ok=True)
            else:
                path.write_bytes(content)
        if not had_link:
            enabled.unlink(missing_ok=True)
        if unit_changed:
            run(['systemctl', 'daemon-reload'])
        if old:
            run(['systemctl', 'restart', service])
        if web_changed:
            run(['nginx', '-t'])
            run(['systemctl', 'reload', 'nginx'])
        raise
    if old:
        replace_link(previous, old)
    try:
        keep = {store.resolve()}
        for link in (current, previous):
            if link.is_symlink():
                candidate = link.resolve() / 'venv'
                if candidate.is_symlink():
                    keep.add(candidate.resolve())
        for child in (base / 'venvs').iterdir():
            if child.is_dir() and child.resolve() not in keep:
                shutil.rmtree(child, ignore_errors=True)
    except Exception:
        pass
    env_path.write_text(json.dumps(environment))
    env_path.chmod(0o600)
    run(['chown', f'{user}:{user}', env_path])
    site.django_settings_module = job.settings_module
    site.django_wsgi_module = job.wsgi_module
    site.python_version = job.python_version
    site.app_root = str(base)
    site.source_path = str(current / relative_source)
    site.venv_path = str(current / 'venv')
    site.gunicorn_service_name = service
    site.nginx_config_path = str(nginx_path)
    site.nginx_enabled_path = str(enabled)
    site.is_provisioned = True
    site.provisioned_at = timezone.now()
    site.save()
    job.release_path = str(release)
    job.save(update_fields=['release_path'])
    record(job, 'Application health check passed; Nginx reloaded. Deployment complete.')


def process_queue():
    if os.geteuid() != 0:
        raise DeployError('The deployment worker must run as root; the web service stays unprivileged.')
    if not settings.PLAZAPANEL_PROVISIONING_ENABLED:
        raise DeployError('Enable PLAZAPANEL_PROVISIONING_ENABLED on the test container first.')
    lock_path = Path('/run/plazapanel-deploy.lock')
    with lock_path.open('w') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        # A killed worker cannot safely replay a partly applied migration.
        Deployment.objects.filter(status='running').update(status='failed', log='Worker interrupted. Inspect the app and database before retrying.', finished_at=timezone.now())
        process_teardowns()
        provision_sweep()
        for job in Deployment.objects.filter(status='pending').select_related('website').order_by('pk')[:10]:
            job.status = 'running'
            job.save(update_fields=['status'])
            try:
                execute(job)
                job.status = 'success'
            except Exception as exc:
                job.status = 'failed'
                record(job, str(exc) if isinstance(exc, DeployError) else f'Deployment failed ({type(exc).__name__}). Inspect worker configuration.')
            finally:
                job.finished_at = timezone.now()
                job.save(update_fields=['status', 'finished_at'])
                shutil.rmtree(Path(settings.PLAZAPANEL_DJANGO_QUEUE) / str(job.pk), ignore_errors=True)
