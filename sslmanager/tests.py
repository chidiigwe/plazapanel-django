from datetime import timedelta
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from tasklog.models import ServerTask
from websites.models import Website
from .models import SSLCertificate

class SSLManagerTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='admin', password='pass12345')
        self.client.login(username='admin', password='pass12345')
        self.website = Website.objects.create(domain='example.com', site_type=Website.SiteType.STATIC, created_by=self.user)

    def test_create_ssl_certificate_record(self):
        cert = SSLCertificate.objects.create(website=self.website, domain='example.com', created_by=self.user)
        self.assertEqual(cert.domain, 'example.com')
        self.assertEqual(cert.status, SSLCertificate.Status.NOT_ISSUED)

    def test_ssl_index_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('sslmanager:index'))
        self.assertEqual(response.status_code, 302)

    def test_ssl_index_loads(self):
        SSLCertificate.objects.create(website=self.website, domain='example.com', created_by=self.user)
        response = self.client.get(reverse('sslmanager:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'example.com')

    def test_create_view_creates_record_and_task(self):
        response = self.client.post(reverse('sslmanager:create'), {'website': self.website.pk, 'domain': 'example.com', 'issuer': "Let's Encrypt", 'status': SSLCertificate.Status.NOT_ISSUED, 'auto_renew': 'on'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(SSLCertificate.objects.filter(domain='example.com').exists())
        self.assertTrue(ServerTask.objects.filter(command__icontains='create_ssl_record').exists())

    def test_issue_action_fails_safely_when_ssl_provisioning_disabled(self):
        cert = SSLCertificate.objects.create(website=self.website, domain='example.com', created_by=self.user)
        response = self.client.post(reverse('sslmanager:issue', args=[cert.pk]))
        self.assertEqual(response.status_code, 302)
        cert.refresh_from_db()
        self.assertEqual(cert.status, SSLCertificate.Status.FAILED)
        self.assertTrue(ServerTask.objects.filter(command__icontains='phase11:issue_ssl', status=ServerTask.Status.FAILED).exists())

    def test_renew_action_fails_safely_when_ssl_provisioning_disabled(self):
        cert = SSLCertificate.objects.create(website=self.website, domain='example.com', created_by=self.user)
        response = self.client.post(reverse('sslmanager:renew', args=[cert.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(ServerTask.objects.filter(command__icontains='phase11:renew_ssl', status=ServerTask.Status.FAILED).exists())

    def test_toggle_force_https_fails_safely_when_ssl_provisioning_disabled(self):
        cert = SSLCertificate.objects.create(website=self.website, domain='example.com', created_by=self.user)
        response = self.client.post(reverse('sslmanager:toggle_force_https', args=[cert.pk]))
        self.assertEqual(response.status_code, 302)
        cert.refresh_from_db()
        self.assertFalse(cert.force_https)
        self.assertTrue(ServerTask.objects.filter(command__icontains='phase11:toggle_force_https', status=ServerTask.Status.FAILED).exists())

    def test_expired_active_cert_reports_expired(self):
        cert = SSLCertificate.objects.create(website=self.website, domain='example.com', status=SSLCertificate.Status.ACTIVE, expires_at=timezone.now() - timedelta(days=1))
        self.assertTrue(cert.is_expired)
        self.assertEqual(cert.status_label, 'Expired')


class SSLProvisioningRenderTests(TestCase):
    def test_ssl_provisioning_flag_defaults_disabled(self):
        from .provisioning import ssl_provisioning_enabled
        self.assertFalse(ssl_provisioning_enabled())

    @override_settings(PLAZAPANEL_SSL_PROVISIONING_ENABLED=True, PLAZAPANEL_PROVISIONING_ENABLED=True)
    def test_ssl_provisioning_flag_can_enable(self):
        from .provisioning import ssl_provisioning_enabled
        self.assertTrue(ssl_provisioning_enabled())
