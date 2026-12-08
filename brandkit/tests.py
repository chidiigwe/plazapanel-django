from django.test import SimpleTestCase


class BrandkitSmokeTests(SimpleTestCase):
    def test_branding_imports(self):
        from .branding import get_branding
        self.assertTrue(callable(get_branding))
