"""Tests for the file-manager root resolution (websites.fileops).

The helper itself is exercised live; these tests pin the web-side
mapping from a Website to its managed roots and per-site user.
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest import mock

from django.test import TestCase

from websites import fileops
from websites.models import Website


class FMRootResolutionTests(TestCase):
    def test_django_pipeline_site_roots(self):
        site_pk = 4242
        base = Path(f'/tmp/fm-test-apps/site-{site_pk}')
        (base / 'releases' / '7').mkdir(parents=True, exist_ok=True)
        (base / 'shared').mkdir(parents=True, exist_ok=True)
        if not (base / 'current').is_symlink():
            (base / 'current').symlink_to(base / 'releases' / '7')
        website = Website(pk=site_pk, domain='x.example', runtime='python',
                          app_template='django')
        with mock.patch.object(fileops, 'APPS_ROOT', Path('/tmp/fm-test-apps')):
            roots = fileops.fm_roots(website)
        keys = [r.key for r in roots]
        self.assertEqual(keys, ['release', 'shared'])
        self.assertTrue(all(r.user == f'ppapp{site_pk}' for r in roots))
        self.assertTrue(roots[0].root.endswith('/releases/7'))

    def test_unknown_site_has_no_roots(self):
        website = Website(pk=999999, domain='none.example', runtime='php',
                          app_template='custom', document_root='')
        with mock.patch.object(fileops, 'APPS_ROOT', Path('/tmp/fm-no-apps')):
            self.assertEqual(fileops.fm_roots(website), [])
            with self.assertRaises(Exception):
                fileops.pick_root(website, None)
