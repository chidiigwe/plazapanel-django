from django.test import SimpleTestCase

class ReleaseCheckSmokeTests(SimpleTestCase):
    def test_checks_import(self):
        from .checks import run_all_checks
        self.assertTrue(callable(run_all_checks))
