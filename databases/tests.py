from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from tasklog.models import ServerTask
from websites.models import Website

from .models import DatabaseAccount, generate_secure_password, normalize_mysql_identifier


class DatabaseAccountModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='owner', password='pass12345')
        self.website = Website.objects.create(domain='Example.COM', site_type=Website.SiteType.PHP, created_by=self.user)

    def test_identifier_normalization(self):
        self.assertEqual(normalize_mysql_identifier('My-DB.example!'), 'my_db_example')

    def test_generated_credentials_are_safe(self):
        credentials = DatabaseAccount.generate_credentials(self.website)
        self.assertTrue(credentials.database_name.startswith('pp_'))
        self.assertTrue(credentials.database_user.startswith('ppu_'))
        self.assertGreaterEqual(len(credentials.password), 20)

    def test_password_token_roundtrip(self):
        db = DatabaseAccount(database_name='pp_test_db', database_user='pp_test_user', website=self.website)
        password = db.set_password('VerySafePassword123_')
        db.created_by = self.user
        db.save()
        self.assertEqual(password, 'VerySafePassword123_')
        self.assertEqual(db.get_password(), 'VerySafePassword123_')

    def test_status_label(self):
        db = DatabaseAccount.objects.create(database_name='pp_test_db', database_user='pp_test_user', website=self.website, created_by=self.user)
        db.set_password(generate_secure_password())
        db.save()
        self.assertEqual(db.status_label, 'Record only')
        db.is_active = False
        db.save()
        self.assertEqual(db.status_label, 'Disabled')


class DatabaseViewsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='owner', password='pass12345')
        self.client.login(username='owner', password='pass12345')
        self.website = Website.objects.create(domain='example.com', site_type=Website.SiteType.STATIC, created_by=self.user)

    def test_create_database_record(self):
        response = self.client.post(reverse('databases:create'), {
            'website': self.website.pk,
            'database_name': 'pp_example_db',
            'database_user': 'pp_example_user',
            'database_host': 'localhost',
            'generate_password': 'on',
            'is_active': 'on',
            'notes': 'Test database',
        })
        self.assertEqual(response.status_code, 200)
        db = DatabaseAccount.objects.get(database_name='pp_example_db')
        self.assertEqual(db.website, self.website)
        self.assertTrue(db.get_password())
        self.assertContains(response, 'Save this password now')
        self.assertEqual(ServerTask.objects.filter(task_type=ServerTask.TaskType.CREATE_DATABASE).count(), 1)

    def test_create_database_with_generated_names(self):
        response = self.client.post(reverse('databases:create'), {
            'website': self.website.pk,
            'database_name': '',
            'database_user': '',
            'database_host': 'localhost',
            'generate_password': 'on',
            'is_active': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(DatabaseAccount.objects.count(), 1)
        db = DatabaseAccount.objects.first()
        self.assertTrue(db.database_name.startswith('pp_'))
        self.assertTrue(db.database_user.startswith('ppu_'))

    def test_database_detail(self):
        db = DatabaseAccount.objects.create(database_name='pp_example_db', database_user='pp_example_user', website=self.website, created_by=self.user)
        db.set_password('Password123_')
        db.save()
        response = self.client.get(db.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'pp_example_db')
        self.assertContains(response, 'pp_example_user')

    def test_delete_database_record(self):
        db = DatabaseAccount.objects.create(database_name='pp_example_db', database_user='pp_example_user', website=self.website, created_by=self.user)
        db.set_password('Password123_')
        db.save()
        response = self.client.post(reverse('databases:delete', kwargs={'pk': db.pk}))
        self.assertRedirects(response, reverse('databases:index'))
        self.assertFalse(DatabaseAccount.objects.filter(pk=db.pk).exists())
        self.assertEqual(ServerTask.objects.filter(task_type=ServerTask.TaskType.DELETE_DATABASE).count(), 1)

from unittest.mock import Mock, patch
from django.test import override_settings

from server.command_runner import ProvisioningDisabled
from .provisioning import database_provisioning_enabled, deprovision_database, provision_database


class DatabaseProvisioningTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='owner2', password='pass12345')
        self.website = Website.objects.create(domain='dbtest.com', site_type=Website.SiteType.PHP, created_by=self.user)
        self.db = DatabaseAccount.objects.create(
            database_name='pp_dbtest',
            database_user='pp_user',
            database_host='localhost',
            website=self.website,
            created_by=self.user,
        )
        self.db.set_password('Password123_')
        self.db.save()

    def test_database_provisioning_disabled_by_default(self):
        self.assertFalse(database_provisioning_enabled())
        with self.assertRaises(ProvisioningDisabled):
            provision_database(self.db, created_by=self.user)
        task = ServerTask.objects.latest('created_at')
        self.assertEqual(task.status, ServerTask.Status.FAILED)
        self.assertIn('disabled', task.error.lower())

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_DB_PROVISIONING_ENABLED=True)
    @patch('server.command_runner.subprocess.run')
    def test_provision_database_success(self, mocked_run):
        mocked_run.return_value = Mock(returncode=0, stdout='', stderr='')
        task = provision_database(self.db, created_by=self.user)
        self.db.refresh_from_db()
        self.assertEqual(task.status, ServerTask.Status.SUCCESS)
        self.assertTrue(self.db.is_provisioned)
        self.assertIsNotNone(self.db.provisioned_at)
        args = mocked_run.call_args.args[0]
        self.assertEqual(args[0], 'mysql')
        self.assertIn('-e', args)
        sql = args[args.index('-e') + 1]
        self.assertIn('CREATE DATABASE IF NOT EXISTS `pp_dbtest`', sql)
        self.assertIn("GRANT ALL PRIVILEGES", sql)

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_DB_PROVISIONING_ENABLED=True)
    @patch('server.command_runner.subprocess.run')
    def test_deprovision_database_success(self, mocked_run):
        self.db.is_provisioned = True
        self.db.save(update_fields=['is_provisioned'])
        mocked_run.return_value = Mock(returncode=0, stdout='', stderr='')
        task = deprovision_database(self.db, created_by=self.user, drop_user=True)
        self.db.refresh_from_db()
        self.assertEqual(task.status, ServerTask.Status.SUCCESS)
        self.assertFalse(self.db.is_provisioned)
        args = mocked_run.call_args.args[0]
        sql = args[args.index('-e') + 1]
        self.assertIn('DROP DATABASE IF EXISTS `pp_dbtest`', sql)
        self.assertIn('DROP USER IF EXISTS', sql)

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_DB_PROVISIONING_ENABLED=True)
    @patch('server.command_runner.subprocess.run')
    def test_failed_mysql_command_logs_failure(self, mocked_run):
        mocked_run.return_value = Mock(returncode=1, stdout='', stderr='Access denied')
        with self.assertRaises(Exception):
            provision_database(self.db, created_by=self.user)
        task = ServerTask.objects.latest('created_at')
        self.assertEqual(task.status, ServerTask.Status.FAILED)
        self.assertIn('Access denied', task.error)


class DatabaseProvisioningViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='owner3', password='pass12345')
        self.client.login(username='owner3', password='pass12345')
        self.website = Website.objects.create(domain='viewdb.com', site_type=Website.SiteType.PHP, created_by=self.user)
        self.db = DatabaseAccount.objects.create(
            database_name='pp_viewdb',
            database_user='pp_viewuser',
            database_host='localhost',
            website=self.website,
            created_by=self.user,
        )
        self.db.set_password('Password123_')
        self.db.save()

    def test_provision_view_disabled_redirects_and_logs_failure(self):
        response = self.client.post(reverse('databases:provision', kwargs={'pk': self.db.pk}))
        self.assertRedirects(response, self.db.get_absolute_url())
        self.assertEqual(ServerTask.objects.latest('created_at').status, ServerTask.Status.FAILED)

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_DB_PROVISIONING_ENABLED=True)
    @patch('server.command_runner.subprocess.run')
    def test_provision_view_success(self, mocked_run):
        mocked_run.return_value = Mock(returncode=0, stdout='', stderr='')
        response = self.client.post(reverse('databases:provision', kwargs={'pk': self.db.pk}))
        self.assertRedirects(response, self.db.get_absolute_url())
        self.db.refresh_from_db()
        self.assertTrue(self.db.is_provisioned)


class DatabaseCredentialToolsTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(username='adminuser', password='pass12345', is_staff=True)
        self.owner = get_user_model().objects.create_user(username='clientuser', password='pass12345')
        self.website = Website.objects.create(domain='credtools.com', site_type=Website.SiteType.PHP, created_by=self.owner)
        self.db = DatabaseAccount.objects.create(
            database_name='pp_credtools',
            database_user='pp_creduser',
            database_host='localhost',
            website=self.website,
            created_by=self.owner,
        )
        self.db.set_password('OldPassword123_')
        self.db.save()

    def test_download_credentials_admin_only(self):
        self.client.login(username='clientuser', password='pass12345')
        response = self.client.get(reverse('databases:download_credentials', kwargs={'pk': self.db.pk}))
        self.assertRedirects(response, self.db.get_absolute_url())

        self.client.login(username='adminuser', password='pass12345')
        response = self.client.get(reverse('databases:download_credentials', kwargs={'pk': self.db.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/plain; charset=utf-8')
        self.assertContains(response, 'pp_credtools')
        self.assertContains(response, 'OldPassword123_')

    def test_reset_password_record_only(self):
        self.client.login(username='adminuser', password='pass12345')
        response = self.client.post(reverse('databases:reset_password', kwargs={'pk': self.db.pk}), {
            'raw_password': 'NewPassword123_',
            'confirm': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.db.refresh_from_db()
        self.assertEqual(self.db.get_password(), 'NewPassword123_')
        self.assertContains(response, 'Save this password now')
        self.assertEqual(ServerTask.objects.latest('created_at').status, ServerTask.Status.SUCCESS)

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_DB_PROVISIONING_ENABLED=True)
    @patch('server.command_runner.subprocess.run')
    def test_connection_test_success(self, mocked_run):
        mocked_run.return_value = Mock(returncode=0, stdout='plazapanel_connection_test\n1\n', stderr='')
        self.db.is_provisioned = True
        self.db.save(update_fields=['is_provisioned'])
        self.client.login(username='adminuser', password='pass12345')
        response = self.client.post(reverse('databases:connection_test', kwargs={'pk': self.db.pk}))
        self.assertRedirects(response, self.db.get_absolute_url())
        task = ServerTask.objects.latest('created_at')
        self.assertEqual(task.status, ServerTask.Status.SUCCESS)
        self.assertIn('********', task.command)
        self.assertNotIn('OldPassword123_', task.command)
