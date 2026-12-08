from django.test import TestCase

from .services import get_server_info_items, get_server_metrics, get_service_statuses


class ServerMetricsTests(TestCase):
    def test_metrics_have_expected_keys(self):
        metrics = get_server_metrics()
        expected_keys = {
            "hostname",
            "primary_ip",
            "os_version",
            "cpu_percent",
            "memory_percent",
            "disk_percent",
            "uptime",
        }
        self.assertTrue(expected_keys.issubset(metrics.keys()))

    def test_info_items_are_template_friendly(self):
        metrics = get_server_metrics()
        items = get_server_info_items(metrics)
        self.assertGreaterEqual(len(items), 7)
        self.assertTrue(all("label" in item and "value" in item for item in items))

    def test_service_statuses_return_list(self):
        statuses = get_service_statuses()
        self.assertGreaterEqual(len(statuses), 3)
        self.assertTrue(all(hasattr(service, "name") for service in statuses))

from unittest.mock import Mock, patch
from django.test import override_settings
from .command_runner import CommandNotApproved, ProvisioningDisabled, run_command
from .safety import SafetyError, sanitize_command_for_log, validate_domain, validate_mysql_identifier, safe_path_under


class Phase14SafetyTests(TestCase):
    def test_validate_domain_accepts_normal_domain(self):
        self.assertEqual(validate_domain('https://Example.COM/path'), 'example.com')

    def test_validate_domain_rejects_path_traversal(self):
        with self.assertRaises(SafetyError):
            validate_domain('../example.com')

    def test_validate_mysql_identifier_rejects_sql_fragments(self):
        with self.assertRaises(SafetyError):
            validate_mysql_identifier('bad;DROP')

    def test_safe_path_under_rejects_outside_root(self):
        with self.assertRaises(SafetyError):
            safe_path_under('/etc/passwd', '/var/www/plazapanel', label='Test path')

    def test_sanitize_command_redacts_passwords(self):
        display = sanitize_command_for_log(['mysql', '--password=secret', '-uroot'])
        self.assertIn('--password=********', display)
        self.assertNotIn('secret', display)

    def test_command_runner_refuses_when_disabled(self):
        with self.assertRaises(ProvisioningDisabled):
            run_command(['nginx', '-t'])

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True)
    def test_command_runner_refuses_unapproved_executable(self):
        with self.assertRaises(CommandNotApproved):
            run_command(['bash', '-c', 'whoami'])

    @override_settings(PLAZAPANEL_PROVISIONING_ENABLED=True)
    @patch('server.command_runner.subprocess.run')
    def test_command_runner_runs_without_shell_and_redacts_display(self, mocked_run):
        mocked_run.return_value = Mock(returncode=0, stdout='ok\n', stderr='')
        result = run_command(['mysql', '--password=secret', '-e', 'SELECT 1'])
        self.assertTrue(result.ok)
        self.assertEqual(result.stdout_text, 'ok')
        self.assertNotIn('secret', result.command)
        self.assertIn('--password=********', result.command)
        self.assertFalse(mocked_run.call_args.kwargs.get('shell', False))

from io import StringIO
from django.core.management import call_command
from django.conf import settings


class Phase17HardeningTests(TestCase):
    def test_admin_url_setting_has_trailing_slash(self):
        self.assertTrue(settings.PLAZAPANEL_ADMIN_URL.endswith('/'))

    @override_settings(
        DEBUG=False,
        SECRET_KEY='test-secret-not-placeholder',
        ALLOWED_HOSTS=['panel.example.com'],
        CSRF_TRUSTED_ORIGINS=['https://panel.example.com'],
        PLAZAPANEL_ADMIN_URL='private-admin/',
        SECURE_SSL_REDIRECT=True,
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_HSTS_SECONDS=31536000,
        SECURE_CONTENT_TYPE_NOSNIFF=True,
    )
    def test_plazapanel_check_strict_passes_with_hardened_settings(self):
        out = StringIO()
        call_command('plazapanel_check', '--strict', stdout=out)
        self.assertIn('No production hardening failures detected', out.getvalue())

    @override_settings(
        DEBUG=False,
        SECRET_KEY='dev-only-change-me',
        ALLOWED_HOSTS=['*'],
        CSRF_TRUSTED_ORIGINS=[],
        PLAZAPANEL_ADMIN_URL='admin/',
        SECURE_SSL_REDIRECT=False,
        SESSION_COOKIE_SECURE=False,
        CSRF_COOKIE_SECURE=False,
        SECURE_HSTS_SECONDS=0,
    )
    def test_plazapanel_check_strict_fails_with_unsafe_settings(self):
        out = StringIO()
        with self.assertRaises(SystemExit):
            call_command('plazapanel_check', '--strict', stdout=out)
        output = out.getvalue()
        self.assertIn('Failures:', output)
        self.assertIn('SECRET_KEY still uses a placeholder value', output)

from .readiness import build_runtime_readiness, summarize_readiness, php_module_loaded, command_exists


class Phase21RuntimeReadinessTests(TestCase):
    def test_runtime_readiness_returns_expected_groups(self):
        groups = build_runtime_readiness()
        titles = [group.title for group in groups]
        self.assertIn("PHP Runtime", titles)
        self.assertIn("Python Runtime", titles)
        self.assertIn("Node.js Runtime", titles)
        self.assertIn("Database Tools", titles)
        self.assertIn("Server Tools", titles)

    def test_runtime_readiness_summary_is_template_friendly(self):
        groups = build_runtime_readiness()
        summary = summarize_readiness(groups)
        self.assertIn("total", summary)
        self.assertIn("ready", summary)
        self.assertIn("missing", summary)
        self.assertIn("percent_ready", summary)
        self.assertGreater(summary["total"], 0)

    def test_readiness_page_requires_login_and_loads(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.create_user(username="admin", password="pass12345", is_staff=True)
        self.client.force_login(user)
        response = self.client.get("/server/readiness/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Runtime Readiness Center")
        self.assertContains(response, "PHP Runtime")

    def test_command_helpers_return_boolean(self):
        self.assertIsInstance(command_exists("python3"), bool)
        self.assertIsInstance(php_module_loaded("pdo_mysql"), bool)

from .php_versions import discover_php_versions, default_php_version, get_php_version_choices, php_fpm_socket_for_version


class Phase23PHPVersionManagerTests(TestCase):
    def test_php_version_discovery_returns_template_friendly_objects(self):
        versions = discover_php_versions()
        self.assertGreaterEqual(len(versions), 1)
        first = versions[0]
        self.assertTrue(hasattr(first, 'version'))
        self.assertTrue(hasattr(first, 'fpm_socket'))
        self.assertTrue(hasattr(first, 'extensions'))

    def test_php_version_choices_are_available(self):
        choices = get_php_version_choices()
        self.assertGreaterEqual(len(choices), 1)
        self.assertTrue(all(len(choice) == 2 for choice in choices))

    def test_php_versions_page_requires_login_and_loads(self):
        from django.contrib.auth import get_user_model
        User = get_user_model()
        user = User.objects.create_user(username='phpadmin', password='pass12345', is_staff=True)
        self.client.force_login(user)
        response = self.client.get('/server/php-versions/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'PHP Version Manager')

    def test_php_socket_helper_uses_version(self):
        self.assertIn('php8.3-fpm.sock', php_fpm_socket_for_version('8.3'))
