import io
import os
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from databases.models import DatabaseAccount
from tasklog.models import ServerTask
from websites.models import Website

from .models import BackupJob
from .provisioning import execute_backup_job


class BackupJobModelTests(TestCase):
    def setUp(self):
        self.website = Website.objects.create(domain='example.com')
        self.database = DatabaseAccount.objects.create(
            website=self.website,
            database_name='pp_example_db',
            database_user='pp_example_user',
        )

    def test_files_backup_requires_website(self):
        backup = BackupJob(backup_type=BackupJob.BackupType.FILES)
        with self.assertRaises(ValidationError):
            backup.full_clean()

    def test_database_backup_requires_database(self):
        backup = BackupJob(backup_type=BackupJob.BackupType.DATABASE)
        with self.assertRaises(ValidationError):
            backup.full_clean()

    def test_full_backup_can_use_website_and_database(self):
        backup = BackupJob.objects.create(
            backup_type=BackupJob.BackupType.FULL,
            website=self.website,
            database=self.database,
            file_path='/var/backups/plazapanel/example.com/full.tar.gz',
            file_size=2048,
        )
        self.assertEqual(backup.target_label, 'example.com + pp_example_db')
        self.assertEqual(backup.human_file_size, '2.0 KB')
        self.assertEqual(backup.status_class, 'status-pending')

    def test_backup_path_must_stay_under_allowed_root(self):
        backup = BackupJob(
            backup_type=BackupJob.BackupType.FULL,
            website=self.website,
            file_path='/tmp/not-allowed.tar.gz',
        )
        with self.assertRaises(ValidationError):
            backup.full_clean()


class BackupProvisioningTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='admin', password='StrongPass123!')

    def test_disabled_backup_marks_failed_task_and_backup(self):
        website = Website.objects.create(domain='example.com', document_root='/var/www/plazapanel/example.com/public_html')
        backup = BackupJob.objects.create(backup_type=BackupJob.BackupType.FILES, website=website)
        with self.assertRaises(Exception):
            execute_backup_job(backup, created_by=self.user)
        backup.refresh_from_db()
        self.assertEqual(backup.status, BackupJob.Status.FAILED)
        self.assertEqual(ServerTask.objects.latest('created_at').status, ServerTask.Status.FAILED)

    def test_real_file_backup_creates_tarball_when_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            web_root = root / 'www'
            docroot = web_root / 'example.com' / 'public_html'
            docroot.mkdir(parents=True)
            (docroot / 'index.html').write_text('<h1>Hello</h1>')
            backup_root = root / 'backups'
            with override_settings(
                PLAZAPANEL_PROVISIONING_ENABLED=True,
                PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True,
                PLAZAPANEL_WEB_ROOT=str(web_root),
                PLAZAPANEL_BACKUP_ROOT=str(backup_root),
            ):
                website = Website.objects.create(domain='example.com', document_root=str(docroot))
                backup = BackupJob.objects.create(backup_type=BackupJob.BackupType.FILES, website=website)
                task = execute_backup_job(backup, created_by=self.user)
                backup.refresh_from_db()
                self.assertEqual(task.status, ServerTask.Status.SUCCESS)
                self.assertEqual(backup.status, BackupJob.Status.SUCCESS)
                self.assertTrue(Path(backup.file_path).exists())
                self.assertGreater(backup.file_size, 0)
                with tarfile.open(backup.file_path, 'r:gz') as tar:
                    names = tar.getnames()
                self.assertIn('public_html/index.html', names)

    def test_real_database_backup_uses_mysqldump_without_logging_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup_root = Path(tmp) / 'backups'
            with override_settings(
                PLAZAPANEL_PROVISIONING_ENABLED=True,
                PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True,
                PLAZAPANEL_BACKUP_ROOT=str(backup_root),
                PLAZAPANEL_MARIADB_PORT='3306',
            ):
                db = DatabaseAccount.objects.create(database_name='pp_example_db', database_user='pp_example_user')
                db.set_password('SecretPass123!')
                db.save()
                backup = BackupJob.objects.create(backup_type=BackupJob.BackupType.DATABASE, database=db)
                completed = Mock(returncode=0, stdout=b'CREATE TABLE test (id int);', stderr=b'')
                with patch('server.command_runner.subprocess.run', return_value=completed) as mocked:
                    task = execute_backup_job(backup, created_by=self.user)
                backup.refresh_from_db()
                self.assertEqual(task.status, ServerTask.Status.SUCCESS)
                self.assertTrue(Path(backup.file_path).exists())
                self.assertNotIn('SecretPass123!', task.command)
                self.assertEqual(mocked.call_args.kwargs['env']['MYSQL_PWD'], 'SecretPass123!')

    def test_full_backup_can_bundle_files_and_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            web_root = root / 'www'
            docroot = web_root / 'example.com' / 'public_html'
            docroot.mkdir(parents=True)
            (docroot / 'index.html').write_text('<h1>Full</h1>')
            backup_root = root / 'backups'
            with override_settings(
                PLAZAPANEL_PROVISIONING_ENABLED=True,
                PLAZAPANEL_BACKUP_PROVISIONING_ENABLED=True,
                PLAZAPANEL_WEB_ROOT=str(web_root),
                PLAZAPANEL_BACKUP_ROOT=str(backup_root),
            ):
                website = Website.objects.create(domain='example.com', document_root=str(docroot))
                db = DatabaseAccount.objects.create(website=website, database_name='pp_example_db', database_user='pp_example_user')
                db.set_password('SecretPass123!')
                db.save()
                backup = BackupJob.objects.create(backup_type=BackupJob.BackupType.FULL, website=website, database=db)
                completed = Mock(returncode=0, stdout=b'CREATE TABLE full_test (id int);', stderr=b'')
                with patch('server.command_runner.subprocess.run', return_value=completed):
                    execute_backup_job(backup, created_by=self.user)
                backup.refresh_from_db()
                self.assertEqual(backup.status, BackupJob.Status.SUCCESS)
                with tarfile.open(backup.file_path, 'r:gz') as tar:
                    names = tar.getnames()
                self.assertIn('website-files.tar.gz', names)
                self.assertIn('database.sql.gz', names)


@override_settings(SECURE_SSL_REDIRECT=False)
class BackupViewsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='admin', password='StrongPass123!', is_staff=True)
        self.client.login(username='admin', password='StrongPass123!')
        self.website = Website.objects.create(domain='example.com', created_by=self.user)
        self.database = DatabaseAccount.objects.create(
            website=self.website,
            database_name='pp_example_db',
            database_user='pp_example_user',
            created_by=self.user,
        )

    def test_backup_index_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('backups:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_create_backup_record_logs_task(self):
        response = self.client.post(reverse('backups:create'), {
            'backup_type': BackupJob.BackupType.FULL,
            'website': self.website.pk,
            'database': self.database.pk,
            'status': BackupJob.Status.PENDING,
            'file_path': '/var/backups/plazapanel/example.com/full.tar.gz',
            'file_size': '0',
            'checksum': '',
            'notes': 'Test backup record',
        })
        self.assertEqual(response.status_code, 302)
        backup = BackupJob.objects.get()
        self.assertEqual(backup.website, self.website)
        self.assertEqual(backup.database, self.database)
        self.assertTrue(ServerTask.objects.filter(command__icontains=f'backup_id={backup.pk}').exists())

    def test_detail_page_loads(self):
        backup = BackupJob.objects.create(
            backup_type=BackupJob.BackupType.FILES,
            website=self.website,
            created_by=self.user,
        )
        response = self.client.get(backup.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'example.com')

    def test_run_backup_view_handles_disabled_provisioning(self):
        backup = BackupJob.objects.create(
            backup_type=BackupJob.BackupType.FILES,
            website=self.website,
            created_by=self.user,
        )
        response = self.client.post(reverse('backups:run', kwargs={'pk': backup.pk}))
        self.assertEqual(response.status_code, 302)
        backup.refresh_from_db()
        self.assertEqual(backup.status, BackupJob.Status.FAILED)

    def test_download_streams_successful_file_under_backup_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup_root = Path(tmp)
            file_path = backup_root / 'example.com' / 'files.tar.gz'
            file_path.parent.mkdir(parents=True)
            file_path.write_bytes(b'backup-data')
            with override_settings(PLAZAPANEL_BACKUP_ROOT=str(backup_root)):
                backup = BackupJob.objects.create(
                    backup_type=BackupJob.BackupType.FILES,
                    website=self.website,
                    status=BackupJob.Status.SUCCESS,
                    file_path=str(file_path),
                    file_size=file_path.stat().st_size,
                )
                response = self.client.get(reverse('backups:download', kwargs={'pk': backup.pk}))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(b''.join(response.streaming_content), b'backup-data')

    def test_restore_confirmation_page_requires_successful_backup(self):
        backup = BackupJob.objects.create(
            backup_type=BackupJob.BackupType.FILES,
            website=self.website,
            created_by=self.user,
        )
        response = self.client.get(reverse('backups:restore', kwargs={'pk': backup.pk}))
        self.assertEqual(response.status_code, 302)

    def test_restore_confirmation_page_loads_for_successful_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            backup_root = Path(tmp)
            file_path = backup_root / 'example.com' / 'files.tar.gz'
            file_path.parent.mkdir(parents=True)
            with tarfile.open(file_path, 'w:gz') as tar:
                data = b'<h1>Restore</h1>'
                info = tarfile.TarInfo('public_html/index.html')
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            with override_settings(PLAZAPANEL_BACKUP_ROOT=str(backup_root)):
                backup = BackupJob.objects.create(
                    backup_type=BackupJob.BackupType.FILES,
                    website=self.website,
                    status=BackupJob.Status.SUCCESS,
                    file_path=str(file_path),
                    file_size=file_path.stat().st_size,
                    created_by=self.user,
                )
                response = self.client.get(reverse('backups:restore', kwargs={'pk': backup.pk}))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'Type RESTORE')

    def test_delete_backup_record_logs_task(self):
        backup = BackupJob.objects.create(
            backup_type=BackupJob.BackupType.FILES,
            website=self.website,
            created_by=self.user,
        )
        response = self.client.post(reverse('backups:delete', kwargs={'pk': backup.pk}))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(BackupJob.objects.filter(pk=backup.pk).exists())
        self.assertTrue(ServerTask.objects.filter(command__icontains=f'backup_id={backup.pk}').exists())
