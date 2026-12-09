"""Tests for the file-manager root resolution (websites.fileops).

The helper itself is exercised live; these tests pin the web-side
mapping from a Website to its managed roots and per-site user, the
sanitising of helper errors before they reach the screen, the browse
view's handling of a file path, and the files template's form layout.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from websites import file_views, fileops
from websites.file_manager import FileManagerError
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


class HelperErrorSanitisationTests(TestCase):
    """A raw Python exception must never become the user's message."""

    def _run_op_with_stderr(self, stderr: bytes):
        proc = mock.Mock(returncode=1, stderr=stderr, stdout=b'')
        root = fileops.FMRoot(
            key='staging', label='Staging',
            root='/srv/plazapanel-apps/site-8/staging', user='ppapp8',
        )
        with mock.patch.object(fileops.subprocess, 'run', return_value=proc):
            with self.assertRaises(FileManagerError) as caught:
                fileops.run_op(root, 'extract', path='a.zip', dest_dir='')
        return str(caught.exception)

    def test_detail_payload_shows_only_the_clean_sentence(self):
        message = self._run_op_with_stderr(json.dumps({
            'ok': False,
            'error': 'The file operation could not be completed. Please try again.',
            'detail': "FileExistsError: [Errno 17] File exists: '/srv/x/compa.zip'",
        }).encode())
        self.assertEqual(
            message,
            'The file operation could not be completed. Please try again.',
        )
        self.assertNotIn('Errno', message)
        self.assertNotIn('FileExistsError', message)

    def test_legacy_raw_exception_payload_is_sanitised(self):
        message = self._run_op_with_stderr(json.dumps({
            'ok': False,
            'error': "FileExistsError: [Errno 17] File exists: '/srv/x/compa.zip'",
        }).encode())
        self.assertEqual(message, fileops.CLEAN_FAILURE)
        self.assertNotIn('Errno', message)

    def test_clean_helper_sentence_passes_through(self):
        message = self._run_op_with_stderr(json.dumps({
            'ok': False, 'error': 'Archive already exists.',
        }).encode())
        self.assertEqual(message, 'Archive already exists.')


class BrowseFilePathTests(TestCase):
    """Browsing to a file path lands on its folder, not an error state."""

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='fm-browse-tester', password='<redacted>'
        )

    def setUp(self):
        self.client.force_login(self.user)
        self.website = Website(
            pk=8, domain='pilot.example', runtime='python',
            app_template='django',
        )
        self.root = fileops.FMRoot(
            key='staging', label='Staging (deploy source)',
            root='/srv/plazapanel-apps/site-8/staging', user='ppapp8',
        )
        patchers = [
            mock.patch.object(
                file_views, 'owned_object_or_404', return_value=self.website
            ),
            mock.patch.object(
                file_views, '_require_file_access', return_value=None
            ),
            mock.patch.object(
                file_views, 'pick_root', return_value=self.root
            ),
            mock.patch.object(
                file_views, 'run_op',
                side_effect=FileManagerError('Not a directory.'),
            ),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.browse_url = reverse('websites:files', kwargs={'pk': 8})

    def test_file_path_redirects_to_parent_folder(self):
        response = self.client.get(
            self.browse_url, {'root': 'staging', 'path': 'compa.zip'}
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn('path=', response.url)
        self.assertNotIn('compa.zip', response.url)


class FilesTemplateFormLayoutTests(TestCase):
    """The per-row action forms must not nest inside the zip form.

    Nested <form> elements are invalid HTML: browsers discard the inner
    tags and merge every input into the outer (zip) form, which once
    submitted a row's file path as the current folder. Row controls now
    bind to standalone forms via the HTML form attribute.
    """

    def _template(self) -> str:
        path = (
            Path(__file__).resolve().parent.parent
            / 'templates' / 'websites' / 'files.html'
        )
        return path.read_text(encoding='utf-8')

    def test_no_form_tags_inside_the_entries_loop(self):
        text = self._template()
        start = text.index('{% for item in entries %}')
        end = text.index('{% empty %}', start)
        self.assertNotIn('<form', text[start:end])

    def test_row_controls_bind_to_external_forms(self):
        text = self._template()
        for op in ('extract', 'rename', 'copy', 'move'):
            self.assertIn(f'form="fm-{op}-', text)
            self.assertIn(f'id="fm-{op}-', text)
