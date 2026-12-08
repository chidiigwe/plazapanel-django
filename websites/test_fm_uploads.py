"""Tests for the file-manager upload limit and batch behaviour.

Part B/C (Dec 8, 2026): the FM per-file limit rose from 64 MB (enforced
only inside the root helper, after a full transfer) to 512 MB, aligned
with the deploy path, and is now also enforced in the upload form and
views — per file, by name, without killing the rest of a batch. The
helper itself is exercised live; these tests pin the web-side rules and
the alignment between the layers.
"""

from __future__ import annotations

from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from websites import file_views, fileops
from websites.forms import WebsiteFileUploadForm
from websites.models import Website

HELPER = Path(__file__).resolve().parent.parent / 'scripts' / 'plazapanel-fileops'


def _messages(response):
    return [str(m) for m in get_messages(response.wsgi_request)]


class UploadLimitAlignmentTests(TestCase):
    def test_web_side_limit_is_512_mb(self):
        self.assertEqual(fileops.MAX_UPLOAD_BYTES, 512 * 1024 * 1024)

    def test_helper_limit_matches(self):
        text = HELPER.read_text(encoding='utf-8')
        self.assertIn('MAX_UPLOAD_BYTES = 512 * 1024 * 1024', text)
        self.assertNotIn('64 MB limit', text)

    def test_form_rejects_oversized_file(self):
        big = SimpleUploadedFile('big.bin', b'x')
        big.size = fileops.MAX_UPLOAD_BYTES + 1
        form = WebsiteFileUploadForm({}, {'uploaded_file': big})
        self.assertFalse(form.is_valid())
        self.assertIn('512 MB', str(form.errors))

    def test_form_accepts_small_file(self):
        form = WebsiteFileUploadForm(
            {}, {'uploaded_file': SimpleUploadedFile('a.txt', b'hi')}
        )
        self.assertTrue(form.is_valid(), form.errors)


class FMUploadViewTests(TestCase):
    """View-level batch semantics, with the root helper mocked out."""

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='fm-tester', password='x'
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
        self.upload_url = reverse('websites:file_upload', kwargs={'pk': 8})
        self.folder_url = reverse(
            'websites:file_upload_folder', kwargs={'pk': 8}
        )
        self.browse_url = reverse('websites:files', kwargs={'pk': 8})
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
                file_views, 'stage_single', return_value=Path('/tmp/staged')
            ),
            mock.patch.object(
                file_views, 'stage_tree',
                return_value=Path('/tmp/staged-tree'),
            ),
            mock.patch.object(file_views, 'cleanup_staging', return_value=None),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        run_patcher = mock.patch.object(
            file_views, 'run_op', return_value={'size': 3, 'copied': 1}
        )
        self.run_op = run_patcher.start()
        self.addCleanup(run_patcher.stop)

    def test_multi_file_upload_processes_every_file(self):
        response = self.client.post(self.upload_url, {
            'root': 'staging', 'path': '',
            'uploaded_file': [
                SimpleUploadedFile('a.txt', b'aaa'),
                SimpleUploadedFile('b.txt', b'bbb'),
            ],
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.run_op.call_count, 2)
        joined = ' '.join(_messages(response))
        self.assertIn('Uploaded 2 files', joined)

    def test_oversized_file_refused_by_name_rest_proceed(self):
        big = SimpleUploadedFile('big.bin', b'x' * 64)
        with mock.patch.object(file_views, 'MAX_UPLOAD_BYTES', 10):
            response = self.client.post(self.upload_url, {
                'root': 'staging', 'path': '',
                'uploaded_file': [
                    SimpleUploadedFile('small.txt', b'12345'),
                    big,
                ],
            })
        self.assertEqual(self.run_op.call_count, 1)
        joined = ' '.join(_messages(response))
        self.assertIn('big.bin', joined)
        self.assertIn('larger than the 512 MB per-file limit', joined)
        self.assertIn('Uploaded small.txt', joined)

    def test_no_file_chosen_is_a_clear_error(self):
        response = self.client.post(self.upload_url, {
            'root': 'staging', 'path': '',
        })
        self.assertIn(
            'Choose a file to upload.', ' '.join(_messages(response))
        )
        self.run_op.assert_not_called()

    def test_folder_upload_skips_oversized_by_path(self):
        big = SimpleUploadedFile('big.bin', b'x' * 64)
        with mock.patch.object(file_views, 'MAX_UPLOAD_BYTES', 10):
            response = self.client.post(self.folder_url, {
                'root': 'staging', 'path': '',
                'folder_files': [
                    SimpleUploadedFile('a.txt', b'12345'),
                    big,
                ],
                'folder_paths': ['proj/a.txt', 'proj/big.bin'],
            })
        joined = ' '.join(_messages(response))
        self.assertIn('proj/big.bin', joined)
        self.assertIn('skipped', joined)
        # The tree op still ran for the remaining file.
        ops = [call.args[1] for call in self.run_op.call_args_list]
        self.assertIn('upload_tree', ops)

    def test_browse_page_advertises_512_and_new_upload_ui(self):
        with mock.patch.object(
            file_views, 'run_op', return_value={'entries': []}
        ):
            response = self.client.get(
                self.browse_url, {'root': 'staging', 'path': ''}
            )
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')
        self.assertIn('Maximum 512 MB per file', content)
        self.assertNotIn('Maximum 64 MB', content)
        self.assertIn('data-fm-upload="files"', content)
        self.assertIn('data-fm-upload="folder"', content)
        self.assertIn('webkitGetAsEntry', content)
        self.assertIn('fm-dropzone', content)


class FMUploadXHRTests(TestCase):
    """The upload queue's contract: a file is "done" only when the JSON
    response names it as stored. Regression tests for the Dec 8, 2026
    forensic fix — before it, folder/drop uploads were one monolithic
    request whose progress bar counted bytes handed to the network, and
    a full bar could accompany zero arrivals at the server."""

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='fm-xhr-tester', password='<redacted>'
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
        self.upload_url = reverse('websites:file_upload', kwargs={'pk': 8})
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
                file_views, 'stage_single', return_value=Path('/tmp/staged')
            ),
            mock.patch.object(file_views, 'cleanup_staging', return_value=None),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        run_patcher = mock.patch.object(
            file_views, 'run_op', return_value={'size': 3, 'copied': 1}
        )
        self.run_op = run_patcher.start()
        self.addCleanup(run_patcher.stop)

    def _xhr_post(self, data):
        return self.client.post(
            self.upload_url, data, HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )

    def test_xhr_upload_confirms_stored_file_as_json(self):
        response = self._xhr_post({
            'root': 'staging', 'path': '',
            'uploaded_file': SimpleUploadedFile('a.txt', b'aaa'),
        })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['uploaded'], ['a.txt'])
        self.assertEqual(payload['errors'], [])
        self.assertTrue(payload['results'][0]['ok'])

    def test_xhr_destination_path_is_the_files_full_path(self):
        response = self._xhr_post({
            'root': 'staging', 'path': '',
            'destination_path': 'proj/core/settings.py',
            'uploaded_file': SimpleUploadedFile('settings.py', b'x=1'),
        })
        self.assertEqual(response.json()['uploaded'], ['proj/core/settings.py'])
        self.assertEqual(self.run_op.call_args.kwargs['path'], 'proj/core/settings.py')

    def test_xhr_oversized_is_an_error_never_an_upload(self):
        big = SimpleUploadedFile('big.bin', b'x' * 64)
        with mock.patch.object(file_views, 'MAX_UPLOAD_BYTES', 10):
            response = self._xhr_post({
                'root': 'staging', 'path': '',
                'uploaded_file': big,
            })
        payload = response.json()
        self.assertEqual(payload['uploaded'], [])
        self.assertEqual(payload['errors'][0]['name'], 'big.bin')
        self.run_op.assert_not_called()

    def test_xhr_helper_failure_is_reported_not_confirmed(self):
        self.run_op.side_effect = file_views.FileManagerError('disk is full')
        response = self._xhr_post({
            'root': 'staging', 'path': '',
            'uploaded_file': SimpleUploadedFile('a.txt', b'aaa'),
        })
        payload = response.json()
        self.assertEqual(payload['uploaded'], [])
        self.assertIn('disk is full', payload['errors'][0]['error'])


class UploaderInvariantTests(TestCase):
    """Source-level invariants for the shipped upload JavaScript.

    The progress counters may advance only on server-confirmed
    completions; folder/drop uploads must be per-file requests, never
    one monolithic FormData; requests must carry a timeout and the UI a
    stall warning; traversal errors must surface (noteScanError).
    """

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='fm-invariant-tester', password='<redacted>'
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
        self.browse_url = reverse('websites:files', kwargs={'pk': 8})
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
                file_views, 'run_op', return_value={'entries': []}
            ),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)

    def _page(self):
        response = self.client.get(
            self.browse_url, {'root': 'staging', 'path': ''}
        )
        self.assertEqual(response.status_code, 200)
        return response.content.decode('utf-8')

    def test_progress_advances_only_on_server_confirmation(self):
        content = self._page()
        self.assertIn('INVARIANT', content)
        self.assertIn('confirmedBytes', content)
        self.assertIn('Confirmed on the server', content)
        # The bar is driven by confirmedBytes, never by xhr.upload bytes.
        self.assertIn('this.confirmedBytes * 100 / this.totalBytes', content)

    def test_no_monolithic_folder_request(self):
        content = self._page()
        # The old drop/folder code packed a whole folder into one FormData.
        self.assertNotIn("append('folder_files'", content)
        self.assertNotIn('append("folder_files"', content)
        # Per-file requests go to the single-file endpoint field.
        self.assertIn("append('uploaded_file', self.localFiles[entry.path])", content)

    def test_timeout_stall_and_scan_error_surfacing(self):
        content = self._page()
        self.assertIn('xhr.timeout', content)
        self.assertIn('STALL WARNING', content)
        self.assertIn('noteScanError', content)
        # entry.file() must carry an error callback: a missing one used to
        # hang the whole traversal silently.
        self.assertIn('entry.file(function (file)', content)
