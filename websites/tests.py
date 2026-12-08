from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from tasklog.models import ServerTask

from .models import Website, normalize_domain


class WebsiteModelTests(TestCase):
    def test_normalize_domain_removes_scheme_www_and_path(self):
        self.assertEqual(normalize_domain('https://www.Example.com/test'), 'example.com')

    def test_website_defaults_are_generated(self):
        website = Website.objects.create(domain='Example.com', site_type=Website.SiteType.PHP)
        self.assertEqual(website.domain, 'example.com')
        self.assertTrue(website.php_enabled)
        self.assertIn('/var/www/plazapanel/example.com/public_html', website.document_root)
        self.assertTrue(website.system_user.startswith('wp_'))

    def test_invalid_domain_is_rejected(self):
        with self.assertRaises(ValidationError):
            Website.objects.create(domain='not a domain')

    def test_document_root_must_stay_under_safe_prefix(self):
        with self.assertRaises(ValidationError):
            Website.objects.create(domain='example.com', document_root='/tmp/example.com')


class WebsiteViewTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='chidi', password='StrongPass12345')
        self.client.force_login(self.user)

    def test_index_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse('websites:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_create_website_record_and_task_log(self):
        response = self.client.post(reverse('websites:create'), {
            'domain': 'example.com',
            'site_type': Website.SiteType.STATIC,
            'document_root': '',
            'is_active': 'on',
            'notes': 'First test site',
        })
        self.assertEqual(response.status_code, 302)
        website = Website.objects.get(domain='example.com')
        self.assertEqual(website.created_by, self.user)
        task = ServerTask.objects.get(task_type=ServerTask.TaskType.CREATE_WEBSITE)
        self.assertEqual(task.status, ServerTask.Status.SUCCESS)
        self.assertIn('domain=example.com', task.command)

    def test_detail_page_loads(self):
        website = Website.objects.create(domain='example.com', created_by=self.user)
        response = self.client.get(reverse('websites:detail', kwargs={'pk': website.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'example.com')

    def test_toggle_active_logs_task(self):
        website = Website.objects.create(domain='example.com', created_by=self.user)
        response = self.client.post(reverse('websites:toggle_active', kwargs={'pk': website.pk}))
        self.assertEqual(response.status_code, 302)
        website.refresh_from_db()
        self.assertFalse(website.is_active)
        self.assertTrue(ServerTask.objects.filter(command__icontains='toggle_website_record').exists())

    def test_suspend_logs_task(self):
        website = Website.objects.create(domain='example.com', created_by=self.user)
        response = self.client.post(reverse('websites:suspend', kwargs={'pk': website.pk}))
        self.assertEqual(response.status_code, 302)
        website.refresh_from_db()
        self.assertTrue(website.is_suspended)
        self.assertFalse(website.is_active)
        self.assertTrue(ServerTask.objects.filter(task_type=ServerTask.TaskType.SUSPEND_WEBSITE).exists())

    def test_delete_removes_record_but_logs_task(self):
        website = Website.objects.create(domain='example.com', created_by=self.user)
        response = self.client.post(reverse('websites:delete', kwargs={'pk': website.pk}))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Website.objects.filter(domain='example.com').exists())
        self.assertTrue(ServerTask.objects.filter(task_type=ServerTask.TaskType.DELETE_WEBSITE).exists())

from pathlib import Path
from tempfile import TemporaryDirectory
from django.test import override_settings
from server.command_runner import ProvisioningDisabled
from .provisioning import provision_website, render_nginx_config


class WebsiteProvisioningTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='provisioner', password='StrongPass12345')

    def test_provisioning_disabled_blocks_real_action(self):
        website = Website.objects.create(domain='disabled-example.com', created_by=self.user)
        with self.assertRaises(ProvisioningDisabled):
            provision_website(website)

    def test_render_nginx_config_includes_domain_and_root(self):
        website = Website.objects.create(domain='nginx-example.com', site_type=Website.SiteType.STATIC, created_by=self.user)
        config = render_nginx_config(website)
        self.assertIn('server_name nginx-example.com www.nginx-example.com;', config)
        self.assertIn(website.document_root, config)

    def test_provision_static_site_without_nginx_in_temp_root(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_WEB_ROOT=root, PLAZAPANEL_USE_NGINX=False):
                website = Website.objects.create(domain='temp-example.com', created_by=self.user)
                report = provision_website(website)
                website.refresh_from_db()
                self.assertTrue(report.ok)
                self.assertTrue(website.is_provisioned)
                self.assertTrue(Path(website.document_root).exists())
                self.assertTrue((Path(website.document_root) / 'index.html').exists())

from django.core.files.uploadedfile import SimpleUploadedFile
from .file_manager import FileManagerError, delete_site_file, list_site_files, read_site_file, upload_site_file, write_site_file


class WebsiteFileManagerTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='files', password='StrongPass12345')
        self.client.force_login(self.user)

    def test_write_read_list_and_delete_site_file(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='files-example.com', created_by=self.user)
                Path(website.document_root).mkdir(parents=True)
                target = write_site_file(website, 'index.html', '<h1>Hello</h1>', create=True)
                self.assertTrue(target.exists())
                content, _ = read_site_file(website, 'index.html')
                self.assertIn('Hello', content)
                items, root_exists = list_site_files(website)
                self.assertTrue(root_exists)
                self.assertEqual(items[0].relative_path, 'index.html')
                delete_site_file(website, 'index.html')
                self.assertFalse(target.exists())

    def test_file_manager_rejects_path_traversal(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='safe-example.com', created_by=self.user)
                Path(website.document_root).mkdir(parents=True)
                with self.assertRaises(FileManagerError):
                    write_site_file(website, '../bad.php', 'bad', create=True)

    def test_upload_blocks_dangerous_extension(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='upload-example.com', created_by=self.user)
                Path(website.document_root).mkdir(parents=True)
                uploaded = SimpleUploadedFile('hack.sh', b'echo bad')
                with self.assertRaises(FileManagerError):
                    upload_site_file(website, uploaded)

    def test_files_page_loads_and_create_file_view_logs_task(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='viewfiles-example.com', created_by=self.user, client_can_manage_files=True)
                Path(website.document_root).mkdir(parents=True)
                response = self.client.get(reverse('websites:files', kwargs={'pk': website.pk}))
                self.assertEqual(response.status_code, 200)
                response = self.client.post(reverse('websites:file_create', kwargs={'pk': website.pk}), {
                    'path': 'dbtest.php',
                    'content': '<?php echo "ok"; ?>',
                })
                self.assertEqual(response.status_code, 302)
                self.assertTrue((Path(website.document_root) / 'dbtest.php').exists())
                self.assertTrue(ServerTask.objects.filter(command__icontains='phase19:create_file').exists())

    def test_file_edit_view_updates_file(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='editfiles-example.com', created_by=self.user, client_can_manage_files=True)
                Path(website.document_root).mkdir(parents=True)
                write_site_file(website, 'index.html', 'Old', create=True)
                response = self.client.post(reverse('websites:file_edit', kwargs={'pk': website.pk}), {
                    'path': 'index.html',
                    'content': 'New',
                })
                self.assertEqual(response.status_code, 302)
                self.assertEqual((Path(website.document_root) / 'index.html').read_text(), 'New')
                self.assertTrue(ServerTask.objects.filter(command__icontains='phase19:edit_file').exists())


from django.core.files.uploadedfile import SimpleUploadedFile
from zipfile import ZipFile
from io import BytesIO
from .deployment import DeploymentError, deploy_zip_to_site


class WebsiteDeploymentTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='deployer', password='StrongPass12345')
        self.client.force_login(self.user)

    def _zip_upload(self, files):
        buffer = BytesIO()
        with ZipFile(buffer, 'w') as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        buffer.seek(0)
        return SimpleUploadedFile('site.zip', buffer.read(), content_type='application/zip')

    def test_deploy_zip_to_site_extracts_safe_files_and_creates_backup(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            backup_root = f'{tmp}/backups'
            with override_settings(PLAZAPANEL_WEB_ROOT=root, PLAZAPANEL_BACKUP_ROOT=backup_root):
                website = Website.objects.create(domain='deploy-example.com', created_by=self.user)
                Path(website.document_root).mkdir(parents=True)
                (Path(website.document_root) / 'old.html').write_text('old', encoding='utf-8')
                upload = self._zip_upload({'index.html': '<h1>New</h1>', 'css/style.css': 'body{}'})
                report = deploy_zip_to_site(website, upload, replace_existing=True, backup_before_deploy=True)
                self.assertTrue(report.ok)
                self.assertEqual(report.files_deployed, 2)
                self.assertTrue((Path(website.document_root) / 'index.html').exists())
                self.assertTrue((Path(website.document_root) / 'css/style.css').exists())
                self.assertFalse((Path(website.document_root) / 'old.html').exists())
                self.assertTrue(Path(report.backup_path).exists())

    def test_deploy_zip_rejects_path_traversal(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='baddeploy-example.com', created_by=self.user)
                Path(website.document_root).mkdir(parents=True)
                upload = self._zip_upload({'../evil.php': 'bad'})
                with self.assertRaises(DeploymentError):
                    deploy_zip_to_site(website, upload)

    def test_deploy_view_logs_task(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            backup_root = f'{tmp}/backups'
            with override_settings(PLAZAPANEL_WEB_ROOT=root, PLAZAPANEL_BACKUP_ROOT=backup_root):
                website = Website.objects.create(domain='viewdeploy-example.com', created_by=self.user, client_can_deploy=True)
                Path(website.document_root).mkdir(parents=True)
                response = self.client.get(reverse('websites:deploy', kwargs={'pk': website.pk}))
                self.assertEqual(response.status_code, 200)
                upload = self._zip_upload({'index.html': 'hello'})
                response = self.client.post(reverse('websites:deploy_zip', kwargs={'pk': website.pk}), {
                    'package': upload,
                    'backup_before_deploy': 'on',
                })
                self.assertEqual(response.status_code, 302)
                self.assertTrue((Path(website.document_root) / 'index.html').exists())
                self.assertTrue(ServerTask.objects.filter(command__icontains='phase20:deploy_zip').exists())


class ManagedHostingFieldsTests(TestCase):
    def test_managed_hosting_defaults_are_client_friendly(self):
        website = Website.objects.create(domain='managed-example.com')
        self.assertEqual(website.client_site_category, Website.ClientSiteCategory.BUSINESS)
        self.assertTrue(website.managed_by_team)
        self.assertEqual(website.runtime, Website.Runtime.STATIC)
        self.assertEqual(website.app_template, Website.AppTemplate.PLAIN_STATIC)
        self.assertEqual(website.client_controls_summary, 'Managed by Website Plaza team')

    def test_php_template_sets_php_runtime_flags(self):
        website = Website.objects.create(domain='wp-example.com', app_template=Website.AppTemplate.WORDPRESS)
        self.assertEqual(website.runtime, Website.Runtime.STATIC)  # input stays recorded unless form selected runtime
        self.assertEqual(website.site_type, Website.SiteType.PHP)
        self.assertTrue(website.php_enabled)

from .provisioning import suspend_website_on_server, unsuspend_website_on_server


class WebsiteSuspensionModeTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='suspendmode', password='StrongPass12345')

    def test_suspended_nginx_config_serves_suspension_root(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_WEB_ROOT=root):
                website = Website.objects.create(domain='suspended-example.com', created_by=self.user)
                website.is_suspended = True
                website.is_active = False
                website.save(update_fields=['is_suspended', 'is_active'])
                config = render_nginx_config(website)
                self.assertIn('/suspended', config)
                self.assertIn('X-PlazaPanel-Suspended', config)
                self.assertNotIn('fastcgi_pass', config)

    def test_suspend_and_unsuspend_without_nginx_in_temp_root(self):
        with TemporaryDirectory() as tmp:
            root = f'{tmp}/sites'
            with override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True, PLAZAPANEL_WEB_ROOT=root, PLAZAPANEL_USE_NGINX=False):
                website = Website.objects.create(domain='suspend-live-example.com', created_by=self.user)
                Path(website.document_root).mkdir(parents=True)
                website.is_provisioned = True
                website.save(update_fields=['is_provisioned'])
                suspend_report = suspend_website_on_server(website)
                website.refresh_from_db()
                self.assertTrue(suspend_report.ok)
                self.assertTrue(website.is_suspended)
                self.assertFalse(website.is_active)
                self.assertTrue((Path(root) / 'suspend-live-example.com' / 'suspended' / 'index.html').exists())
                unsuspend_report = unsuspend_website_on_server(website)
                website.refresh_from_db()
                self.assertTrue(unsuspend_report.ok)
                self.assertFalse(website.is_suspended)
                self.assertTrue(website.is_active)
