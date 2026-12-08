from django.test import SimpleTestCase


class ReleaseOpsSmokeTests(SimpleTestCase):
    def test_release_info_imports(self):
        from .release_info import collect_release_info
        self.assertTrue(callable(collect_release_info))
