"""Tests for manifest-first upload sessions (Dec 8, 2026 rewrite).

The upload client no longer fires files at the server and hopes: it
declares the whole tree as a manifest, the server records it as an
UploadSession, creates the folder skeleton (empty folders included),
reports which files are already present at the declared size, accepts
the rest one per request, and verifies the tree against the manifest
at the end. These tests pin that contract with the root helper mocked
out, following the pattern of test_fm_uploads.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from websites import fileops, upload_sessions
from websites.file_manager import FileManagerError
from websites.models import UploadEntry, UploadSession, Website

ROOT = fileops.FMRoot(
    key='staging', label='Staging (deploy source)',
    root='/srv/plazapanel-apps/site-8/staging', user='ppapp8',
)

MANIFEST = {
    'dirs': ['proj', 'proj/core', 'proj/empty'],
    'files': [
        {'path': 'proj/a.txt', 'size': 3},
        {'path': 'proj/core/settings.py', 'size': 10},
    ],
}


def make_run_op(stat_results=None, upload_size=3, mkdir_status='created'):
    """An op-aware stand-in for fileops.run_op."""
    def _run_op(fm_root, op, **params):
        if op == 'mkdir_tree':
            return {
                'results': {p: mkdir_status for p in params['paths']},
                'created': len(params['paths']),
                'existing': 0,
            }
        if op == 'stat_tree':
            return {'results': stat_results if stat_results is not None else {}}
        if op == 'upload':
            return {'size': upload_size}
        raise AssertionError(f'unexpected helper op: {op}')
    return _run_op


class UploadSessionTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username='session-tester', password='<redacted>'
        )

    def setUp(self):
        self.client.force_login(self.user)
        self.website = Website.objects.create(
            domain='session.example', runtime='python',
            app_template='django', created_by=self.user,
        )
        self.create_url = reverse(
            'websites:file_upload_session_create', kwargs={'pk': self.website.pk}
        )
        patchers = [
            mock.patch.object(
                upload_sessions, '_setup',
                return_value=(self.website, ROOT, ''),
            ),
            mock.patch.object(
                upload_sessions, 'owned_object_or_404', return_value=self.website
            ),
            mock.patch.object(
                upload_sessions, '_require_file_access', return_value=None
            ),
            mock.patch.object(
                upload_sessions, 'pick_root', return_value=ROOT
            ),
            mock.patch.object(
                upload_sessions, 'stage_single', return_value=Path('/tmp/staged')
            ),
            mock.patch.object(
                upload_sessions, 'cleanup_staging', return_value=None
            ),
        ]
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        self.run_op_patcher = mock.patch.object(
            upload_sessions, 'run_op', side_effect=make_run_op()
        )
        self.run_op = self.run_op_patcher.start()
        self.addCleanup(self.run_op_patcher.stop)

    def open_session(self, manifest=None):
        response = self.client.post(self.create_url, {
            'root': 'staging', 'path': '',
            'manifest': json.dumps(manifest or MANIFEST),
        })
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['session']

    def url(self, name, session_id):
        return reverse(
            f'websites:file_upload_session_{name}',
            kwargs={'pk': self.website.pk, 'session_id': session_id},
        )


class UploadSessionCreateTests(UploadSessionTestBase):
    def test_create_records_manifest_and_creates_skeleton(self):
        payload = self.open_session()
        self.assertFalse(payload['resumed'])
        self.assertEqual(payload['totals']['files'], 2)
        self.assertEqual(payload['totals']['dirs'], 3)
        # Every declared folder — the empty one included — was created
        # up front, in ONE helper call.
        mkdir_calls = [
            c for c in self.run_op.call_args_list if c.args[1] == 'mkdir_tree'
        ]
        self.assertEqual(len(mkdir_calls), 1)
        self.assertEqual(
            sorted(mkdir_calls[0].kwargs['paths']),
            ['proj', 'proj/core', 'proj/empty'],
        )
        self.assertEqual(payload['totals']['dirs_confirmed'], 3)
        states = {e['path']: e['state'] for e in payload['entries']}
        self.assertEqual(states['proj/empty'], 'confirmed')
        self.assertEqual(states['proj/a.txt'], 'pending')

    def test_create_rejects_unsafe_paths(self):
        response = self.client.post(self.create_url, {
            'root': 'staging', 'path': '',
            'manifest': json.dumps({
                'dirs': [], 'files': [{'path': '../evil.txt', 'size': 1}],
            }),
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(UploadSession.objects.count(), 0)

    def test_oversized_file_is_refused_and_excluded_from_totals(self):
        with mock.patch.object(upload_sessions, 'MAX_UPLOAD_BYTES', 10):
            payload = self.open_session({
                'dirs': [],
                'files': [
                    {'path': 'small.txt', 'size': 5},
                    {'path': 'big.bin', 'size': 64},
                ],
            })
        self.assertEqual(payload['totals']['files'], 1)
        self.assertEqual(payload['totals']['refused'], 1)
        states = {e['path']: e['state'] for e in payload['entries']}
        self.assertEqual(states['big.bin'], 'refused')

    def test_resume_reopens_same_session_and_skips_present_files(self):
        first = self.open_session()
        self.run_op.side_effect = make_run_op(stat_results={
            'proj/a.txt': {'exists': True, 'is_dir': False, 'is_link': False, 'size': 3},
        })
        second = self.open_session()
        self.assertTrue(second['resumed'])
        self.assertEqual(second['id'], first['id'])
        self.assertEqual(UploadSession.objects.count(), 1)
        self.assertEqual(second['totals']['present_files'], 1)
        self.assertEqual(second['totals']['confirmed_files'], 1)
        states = {e['path']: e['state'] for e in second['entries']}
        self.assertEqual(states['proj/a.txt'], 'present')
        self.assertEqual(states['proj/core/settings.py'], 'pending')

    def test_changed_file_goes_back_to_pending(self):
        first = self.open_session()
        entry = UploadEntry.objects.get(
            session_id=first['id'], rel_path='proj/a.txt'
        )
        entry.state = UploadEntry.State.CONFIRMED
        entry.save(update_fields=['state'])
        self.run_op.side_effect = make_run_op(stat_results={
            'proj/a.txt': {'exists': True, 'is_dir': False, 'is_link': False, 'size': 99},
        })
        second = self.open_session()
        states = {e['path']: e['state'] for e in second['entries']}
        self.assertEqual(states['proj/a.txt'], 'pending')


class UploadSessionFileTests(UploadSessionTestBase):
    def test_file_upload_confirms_entry_and_updates_totals(self):
        session = self.open_session()
        response = self.client.post(self.url('file', session['id']), {
            'rel_path': 'proj/a.txt',
            'uploaded_file': SimpleUploadedFile('a.txt', b'aaa'),
        })
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload['entry']['state'], 'confirmed')
        self.assertEqual(payload['session']['totals']['confirmed_files'], 1)
        entry = UploadEntry.objects.get(
            session_id=session['id'], rel_path='proj/a.txt'
        )
        self.assertEqual(entry.state, UploadEntry.State.CONFIRMED)
        self.assertEqual(
            UploadSession.objects.get(pk=session['id']).state,
            UploadSession.State.UPLOADING,
        )

    def test_helper_failure_marks_failed_never_confirmed(self):
        session = self.open_session()
        good = make_run_op()

        def flaky(fm_root, op, **params):
            if op == 'upload':
                raise FileManagerError('disk is full')
            return good(fm_root, op, **params)

        self.run_op.side_effect = flaky
        response = self.client.post(self.url('file', session['id']), {
            'rel_path': 'proj/a.txt',
            'uploaded_file': SimpleUploadedFile('a.txt', b'aaa'),
        })
        payload = response.json()
        self.assertEqual(payload['entry']['state'], 'failed')
        self.assertIn('disk is full', payload['entry']['error'])
        self.assertEqual(payload['session']['totals']['confirmed_files'], 0)

    def test_file_not_in_manifest_is_404(self):
        session = self.open_session()
        response = self.client.post(self.url('file', session['id']), {
            'rel_path': 'proj/nope.txt',
            'uploaded_file': SimpleUploadedFile('nope.txt', b'x'),
        })
        self.assertEqual(response.status_code, 404)

    def test_abandoned_session_rejects_files(self):
        session = self.open_session()
        self.client.post(self.url('abandon', session['id']), {})
        response = self.client.post(self.url('file', session['id']), {
            'rel_path': 'proj/a.txt',
            'uploaded_file': SimpleUploadedFile('a.txt', b'aaa'),
        })
        self.assertEqual(response.status_code, 409)


class UploadSessionCompleteTests(UploadSessionTestBase):
    ALL_PRESENT = {
        'proj': {'exists': True, 'is_dir': True, 'is_link': False, 'size': 0},
        'proj/core': {'exists': True, 'is_dir': True, 'is_link': False, 'size': 0},
        'proj/empty': {'exists': True, 'is_dir': True, 'is_link': False, 'size': 0},
        'proj/a.txt': {'exists': True, 'is_dir': False, 'is_link': False, 'size': 3},
        'proj/core/settings.py': {'exists': True, 'is_dir': False, 'is_link': False, 'size': 10},
    }

    def test_complete_when_tree_matches_manifest(self):
        self.run_op.side_effect = make_run_op(stat_results=self.ALL_PRESENT)
        session = self.open_session()
        response = self.client.post(self.url('complete', session['id']), {})
        payload = response.json()
        self.assertEqual(payload['session']['state'], 'complete')
        self.assertEqual(payload['report']['files_verified'], 2)
        self.assertEqual(payload['report']['missing_count'], 0)
        self.assertEqual(payload['report']['dirs_missing_count'], 0)

    def test_complete_with_missing_file_is_incomplete_and_named(self):
        session = self.open_session()
        partial = dict(self.ALL_PRESENT)
        del partial['proj/core/settings.py']
        self.run_op.side_effect = make_run_op(stat_results=partial)
        response = self.client.post(self.url('complete', session['id']), {})
        payload = response.json()
        self.assertEqual(payload['session']['state'], 'incomplete')
        self.assertEqual(payload['report']['missing'], ['proj/core/settings.py'])
        # ...and the session can be re-opened to resume exactly that gap.
        reopened = self.open_session()
        self.assertEqual(reopened['id'], session['id'])
        self.assertTrue(reopened['resumed'])


class UploadSessionStateTests(UploadSessionTestBase):
    def test_state_endpoint_reports_server_side_totals(self):
        session = self.open_session()
        response = self.client.get(self.url('state', session['id']))
        payload = response.json()['session']
        self.assertEqual(payload['id'], session['id'])
        self.assertEqual(payload['totals']['files'], 2)
        self.assertEqual(len(payload['entries']), 5)

    def test_create_after_abandon_makes_a_new_session(self):
        first = self.open_session()
        self.client.post(self.url('abandon', first['id']), {})
        second = self.open_session()
        self.assertNotEqual(second['id'], first['id'])
        self.assertFalse(second['resumed'])
        self.assertEqual(UploadSession.objects.count(), 2)
