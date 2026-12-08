import json
import logging
import os
import subprocess
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from websites.models import Website
from .forms import DeployForm
from .models import Deployment


def queue_root():
    return Path(settings.PLAZAPANEL_DJANGO_QUEUE)


logger = logging.getLogger(__name__)

APPS_ROOT = Path('/srv/plazapanel-apps')


def nudge_worker():
    """Best-effort immediate start of the deployment worker.

    Removes the queue pickup wait on the happy path; the one-minute
    systemd timer remains the fallback. Failures are silent by design:
    the timer will pick the job up anyway.
    """
    try:
        subprocess.run(
            ['sudo', '-n', '/usr/bin/systemctl', 'start', 'plazapanel-deploy-worker.service'],
            capture_output=True, timeout=15, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        pass


def staged_project_root(website):
    """Return the staging directory holding a deployable project, or None.

    Mirrors the ZIP rule: manage.py + requirements.txt either directly in
    the staging root or inside a single wrapping folder.
    """
    staging = APPS_ROOT / f'site-{website.pk}' / 'staging'
    if not staging.is_dir():
        return None
    if (staging / 'manage.py').is_file() and (staging / 'requirements.txt').is_file():
        return staging
    children = [child for child in staging.iterdir() if child.is_dir()
                and (child / 'manage.py').is_file() and (child / 'requirements.txt').is_file()]
    return children[0] if len(children) == 1 else None


@staff_member_required(login_url='accounts:login')
def manage(request, pk):
    website = get_object_or_404(Website, pk=pk)
    form = DeployForm(initial={
        'settings_module': website.django_settings_module or 'config.settings',
        'wsgi_module': website.django_wsgi_module or 'config.wsgi:application',
        'python_version': website.python_version or '3.12',
    })
    if request.method == 'POST':
        action = request.POST.get('action', 'deploy')
        with transaction.atomic():
            website = Website.objects.select_for_update().get(pk=pk)
            if website.django_deployments.filter(status__in=['pending', 'running']).exists():
                messages.error(request, 'A deployment action is already queued or running for this website.')
                return redirect('djangoapps:manage', pk=pk)
            if action in {'restart', 'rollback', 'logs'}:
                Deployment.objects.create(website=website, created_by=request.user, action=action)
                messages.success(request, f'{action.title()} queued. Refresh to see progress.')
                nudge_worker()
                return redirect('djangoapps:manage', pk=pk)
            form = DeployForm(request.POST, request.FILES)
            if form.is_valid():
                if website.runtime != Website.Runtime.PYTHON or website.app_template != Website.AppTemplate.DJANGO:
                    form.add_error(None, 'Edit this website and select Python runtime and Django framework first.')
                elif not form.cleaned_data['package'] and staged_project_root(website) is None:
                    form.add_error('package', 'Choose a ZIP to upload, or stage the project first: open this site\'s file manager, upload the project into the Staging root, then deploy with the package left empty.')
                else:
                    data = form.cleaned_data
                    job = Deployment.objects.create(website=website, created_by=request.user,
                        settings_module=data['settings_module'], wsgi_module=data['wsgi_module'],
                        python_version=data['python_version'], run_migrations=data['run_migrations'])
                    folder = queue_root() / str(job.pk)
                    try:
                        folder.mkdir(parents=True, mode=0o700)
                        if data['package']:
                            with (folder / 'package.zip').open('wb') as handle:
                                os.chmod(handle.name, 0o600)
                                for chunk in data['package'].chunks():
                                    handle.write(chunk)
                        env_path = folder / 'environment.json'
                        env_path.write_text(json.dumps(data['environment']))
                        env_path.chmod(0o600)
                    except OSError:
                        job.delete()
                        form.add_error(None, 'Cannot save the deployment package. Check the private deployment queue directory permissions.')
                    else:
                        messages.success(request, 'Deployment queued. Refresh this page to see progress.')
                        nudge_worker()
                        return redirect('djangoapps:manage', pk=pk)
    if request.method == 'POST' and form.errors:
        logger.warning('Deploy form rejected for website %s (%s) by %s: %s',
                       website.pk, website.domain, request.user, form.errors.as_json())
    jobs = website.django_deployments.all()[:10]
    return render(request, 'djangoapps/manage.html', {'website': website, 'form': form, 'jobs': jobs, 'active_nav': 'websites', 'staged_project': staged_project_root(website) is not None})
