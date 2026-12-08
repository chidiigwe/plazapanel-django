from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from backups.models import BackupJob
from databases.models import DatabaseAccount
from sslmanager.models import SSLCertificate
from tasklog.models import ServerTask
from websites.models import Website


class Phase15OwnershipPermissionTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.alice = User.objects.create_user(username='alice', password='pass12345')
        self.bob = User.objects.create_user(username='bob', password='pass12345')
        self.admin = User.objects.create_user(username='admin', password='pass12345', is_staff=True)
        self.alice_site = Website.objects.create(domain='alice.example.com', created_by=self.alice)
        self.bob_site = Website.objects.create(domain='bob.example.com', created_by=self.bob)

    def test_client_website_list_is_limited_to_owned_records(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('websites:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'alice.example.com')
        self.assertNotContains(response, 'bob.example.com')

    def test_client_cannot_open_another_users_website(self):
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(self.bob_site.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_staff_can_see_all_websites(self):
        self.client.login(username='admin', password='pass12345')
        response = self.client.get(reverse('websites:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'alice.example.com')
        self.assertContains(response, 'bob.example.com')

    def test_database_access_includes_assigned_website_owner(self):
        database = DatabaseAccount.objects.create(
            website=self.alice_site,
            database_name='pp_alice_db',
            database_user='pp_alice_user',
            created_by=None,
        )
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(database.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(database.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_ssl_access_includes_assigned_website_owner(self):
        cert = SSLCertificate.objects.create(website=self.alice_site, domain=self.alice_site.domain, created_by=None)
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(cert.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(cert.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_backup_access_includes_linked_website_owner(self):
        backup = BackupJob.objects.create(backup_type=BackupJob.BackupType.FILES, website=self.alice_site, created_by=None)
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(backup.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.client.logout()
        self.client.login(username='bob', password='pass12345')
        response = self.client.get(backup.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_task_logs_are_limited_to_task_creator_for_clients(self):
        ServerTask.objects.create(title='Alice task', created_by=self.alice)
        ServerTask.objects.create(title='Bob task', created_by=self.bob)
        self.client.login(username='alice', password='pass12345')
        response = self.client.get(reverse('tasklog:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Alice task')
        self.assertNotContains(response, 'Bob task')
