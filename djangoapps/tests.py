import io
import json
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, SimpleTestCase, override_settings
from django.core.files.uploadedfile import SimpleUploadedFile
from websites.models import Website
from .archives import copy_staged_tree, extract_package, DeployError
from .forms import DeployForm, parse_environment
from .models import Deployment


def package(entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        for name, value in entries.items():
            archive.writestr(name, value)
    stream.seek(0)
    return stream


class ArchiveTests(SimpleTestCase):
    def test_wrapped_project(self):
        with tempfile.TemporaryDirectory() as directory:
            root = extract_package(package({'project/manage.py': '', 'project/requirements.txt': 'Django'}), Path(directory) / 'release')
            self.assertEqual(root.name, 'project')

    def test_skips_virtualenv_caches_and_vcs(self):
        entries = {
            'project/manage.py': '',
            'project/requirements.txt': 'Django',
            'project/venv/lib/python3.12/site-packages/junk.py': 'x',
            'project/.venv/pyvenv.cfg': 'x',
            'project/__pycache__/mod.cpython-312.pyc': 'x',
            'project/.git/config': 'x',
            'project/app/__pycache__/views.cpython-312.pyc': 'x',
        }
        report = []
        with tempfile.TemporaryDirectory() as directory:
            root = extract_package(package(entries), Path(directory) / 'release', report=report)
            self.assertEqual(root.name, 'project')
            self.assertFalse((root / 'venv').exists())
            self.assertFalse((root / '.git').exists())
            self.assertTrue(any('Skipped' in line for line in report))

    def test_size_limit_counts_only_extracted_entries(self):
        entries = {'manage.py': '', 'requirements.txt': 'Django'}
        entries.update({f'venv/pkg/mod{i}.py': 'x' for i in range(50)})
        with tempfile.TemporaryDirectory() as directory:
            # 52 real+dir entries would pass anyway; junk must not count.
            root = extract_package(package(entries), Path(directory) / 'release')
            self.assertEqual(root.name, 'release')
        entries = {f'app/mod{i}.py': 'x' for i in range(10)}
        entries.update({'manage.py': '', 'requirements.txt': 'Django'})
        with tempfile.TemporaryDirectory() as directory:
            with patch('djangoapps.archives.MAX_ENTRIES', 5):
                with self.assertRaises(DeployError) as caught:
                    extract_package(package(entries), Path(directory) / 'release')
            self.assertIn('too large to deploy', str(caught.exception))

    def test_rejects_traversal_absolute_secret_and_symlink(self):
        for name in ['../outside', '/outside', 'a/../../outside', 'a\\outside', '.env', 'project/.env.production', 'db.sqlite3']:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                with self.assertRaises(DeployError):
                    extract_package(package({name: 'bad'}), Path(directory) / 'release')
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            item = zipfile.ZipInfo('link')
            item.external_attr = 0o120777 << 16
            archive.writestr(item, '/etc/passwd')
        stream.seek(0)
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(DeployError):
            extract_package(stream, Path(directory) / 'release')

    def test_reserved_environment(self):
        for key in ['PATH', 'LD_PRELOAD', 'PYTHONPATH', 'DJANGO_SETTINGS_MODULE']:
            with self.assertRaises(ValidationError):
                parse_environment(f'{key}=unsafe')
        self.assertEqual(parse_environment('SECRET_KEY=a=b\n# comment'), {'SECRET_KEY': 'a=b'})


class AccessTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user('owner', password='test')
        self.admin = get_user_model().objects.create_user('admin', password='test', is_staff=True)
        self.site = Website.objects.create(domain='demo.example.com', runtime='python', app_template='django', created_by=self.owner)
        self.url = f'/django-apps/{self.site.pk}/'

    def test_client_cannot_queue_or_read_deployments(self):
        self.client.force_login(self.owner)
        response = self.client.post(self.url, {'action': 'restart'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Deployment.objects.exists())

    def test_post_requires_csrf(self):
        from django.test import Client
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.admin)
        self.assertEqual(client.post(self.url, {'action': 'restart'}).status_code, 403)

    def test_queues_private_package_and_prevents_duplicate(self):
        self.client.force_login(self.admin)
        with tempfile.TemporaryDirectory() as directory, override_settings(PLAZAPANEL_DJANGO_QUEUE=directory):
            upload = SimpleUploadedFile('project.zip', package({'manage.py': '', 'requirements.txt': ''}).getvalue())
            response = self.client.post(self.url, {'package': upload, 'settings_module': 'config.settings', 'wsgi_module': 'config.wsgi:application', 'python_version': '3.12', 'environment': 'SECRET_KEY=private-value'})
            self.assertEqual(response.status_code, 302)
            job = Deployment.objects.get()
            secret = Path(directory) / str(job.pk) / 'environment.json'
            self.assertEqual(secret.stat().st_mode & 0o777, 0o600)
            self.assertNotIn('private-value', job.log)
            self.client.post(self.url, {'action': 'restart'})
            self.assertEqual(Deployment.objects.count(), 1)

    def test_worker_failure_is_recorded_and_upload_removed(self):
        from .worker import process_queue
        job = Deployment.objects.create(website=self.site, created_by=self.admin)
        with tempfile.TemporaryDirectory() as directory, override_settings(PLAZAPANEL_DJANGO_QUEUE=directory, PLAZAPANEL_PROVISIONING_ENABLED=True):
            (Path(directory) / str(job.pk)).mkdir()
            with patch('djangoapps.worker.os.geteuid', return_value=0), patch('djangoapps.worker.execute', side_effect=DeployError('Health check failed')):
                process_queue()
            job.refresh_from_db()
            self.assertEqual(job.status, 'failed')
            self.assertIn('Health check failed', job.log)
            self.assertFalse((Path(directory) / str(job.pk)).exists())


class StagedTreeTests(SimpleTestCase):
    def _stage(self, root, files):
        for name, content in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content)

    def test_flat_project(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / 'staging'
            staging.mkdir()
            self._stage(staging, {
                'manage.py': '', 'requirements.txt': 'Django',
                'app/__init__.py': '', 'app/__pycache__/x.pyc': 'junk',
            })
            report = []
            root = copy_staged_tree(staging, Path(directory) / 'release', report=report)
            self.assertTrue((root / 'manage.py').is_file())
            self.assertFalse((root / 'app' / '__pycache__').exists())
            self.assertTrue(any('Skipped' in line for line in report))

    def test_wrapped_project_is_flattened(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / 'staging'
            staging.mkdir()
            self._stage(staging, {'proj/manage.py': '', 'proj/requirements.txt': 'Django'})
            root = copy_staged_tree(staging, Path(directory) / 'release')
            self.assertEqual(root, Path(directory) / 'release')
            self.assertTrue((root / 'manage.py').is_file())

    def test_env_file_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / 'staging'
            staging.mkdir()
            self._stage(staging, {'manage.py': '', 'requirements.txt': 'Django', '.env': 'SECRET=1'})
            with self.assertRaises(DeployError):
                copy_staged_tree(staging, Path(directory) / 'release')

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / 'staging'
            staging.mkdir()
            self._stage(staging, {'manage.py': '', 'requirements.txt': 'Django'})
            (staging / 'link.py').symlink_to('/etc/hostname')
            with self.assertRaises(DeployError):
                copy_staged_tree(staging, Path(directory) / 'release')

    def test_missing_requirements_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory) / 'staging'
            staging.mkdir()
            self._stage(staging, {'manage.py': ''})
            with self.assertRaises(DeployError):
                copy_staged_tree(staging, Path(directory) / 'release')


class DeployFormPackageTests(SimpleTestCase):
    def test_package_is_optional(self):
        form = DeployForm(data={
            'settings_module': 'config.settings',
            'wsgi_module': 'config.wsgi:application',
            'python_version': '3.12',
            'environment': '',
            'run_migrations': 'on',
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertIsNone(form.cleaned_data['package'])
