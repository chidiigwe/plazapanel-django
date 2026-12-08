import json
import os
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
                return redirect('djangoapps:manage', pk=pk)
            form = DeployForm(request.POST, request.FILES)
            if form.is_valid():
                if website.runtime != Website.Runtime.PYTHON or website.app_template != Website.AppTemplate.DJANGO:
                    form.add_error(None, 'Edit this website and select Python runtime and Django framework first.')
                else:
                    data = form.cleaned_data
                    job = Deployment.objects.create(website=website, created_by=request.user,
                        settings_module=data['settings_module'], wsgi_module=data['wsgi_module'],
                        python_version=data['python_version'], run_migrations=data['run_migrations'])
                    folder = queue_root() / str(job.pk)
                    try:
                        folder.mkdir(parents=True, mode=0o700)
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
                        return redirect('djangoapps:manage', pk=pk)
    jobs = website.django_deployments.all()[:10]
    return render(request, 'djangoapps/manage.html', {'website': website, 'form': form, 'jobs': jobs, 'active_nav': 'websites'})
