from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import ServerTask
from .services import create_task, task_context


class ServerTaskModelTests(TestCase):
    def test_create_task_defaults_to_pending(self):
        task = ServerTask.objects.create(title='Prepare website', task_type=ServerTask.TaskType.CREATE_WEBSITE)
        self.assertEqual(task.status, ServerTask.Status.PENDING)
        self.assertFalse(task.is_finished)

    def test_mark_success_sets_completed_at(self):
        task = ServerTask.objects.create(title='Check service')
        task.mark_running()
        task.mark_success(output='OK')
        task.refresh_from_db()
        self.assertEqual(task.status, ServerTask.Status.SUCCESS)
        self.assertEqual(task.output, 'OK')
        self.assertIsNotNone(task.started_at)
        self.assertIsNotNone(task.completed_at)
        self.assertTrue(task.is_finished)

    def test_mark_failed_sets_error(self):
        task = ServerTask.objects.create(title='Check service')
        task.mark_failed(error='Something failed')
        task.refresh_from_db()
        self.assertEqual(task.status, ServerTask.Status.FAILED)
        self.assertEqual(task.error, 'Something failed')
        self.assertTrue(task.is_finished)


class TaskLogServiceTests(TestCase):
    def test_create_task_service_sets_user(self):
        user = get_user_model().objects.create_user(username='chidi', password='pass12345')
        task = create_task(title='Create database', task_type=ServerTask.TaskType.CREATE_DATABASE, created_by=user)
        self.assertEqual(task.created_by, user)
        self.assertEqual(task.status, ServerTask.Status.PENDING)

    def test_task_context_marks_success(self):
        with task_context(title='Safe action', command='approved:noop') as task:
            task.output = 'Inside context'
        task.refresh_from_db()
        self.assertEqual(task.status, ServerTask.Status.SUCCESS)
        self.assertIn('Completed', task.output)

    def test_task_context_marks_failed(self):
        with self.assertRaises(ValueError):
            with task_context(title='Unsafe action'):
                raise ValueError('blocked')
        task = ServerTask.objects.get(title='Unsafe action')
        self.assertEqual(task.status, ServerTask.Status.FAILED)
        self.assertEqual(task.error, 'blocked')


class TaskLogViewTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username='admin', password='pass12345')

    def test_task_list_requires_login(self):
        response = self.client.get(reverse('tasklog:index'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_task_list_loads_for_authenticated_user(self):
        self.client.login(username='admin', password='pass12345')
        ServerTask.objects.create(title='Create website', task_type=ServerTask.TaskType.CREATE_WEBSITE, created_by=self.user)
        response = self.client.get(reverse('tasklog:index'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Create website')
        self.assertContains(response, 'Server action audit trail')

    def test_task_detail_loads_for_authenticated_user(self):
        self.client.login(username='admin', password='pass12345')
        task = ServerTask.objects.create(title='Issue SSL', task_type=ServerTask.TaskType.ISSUE_SSL, command='approved:issue_ssl', created_by=self.user)
        response = self.client.get(reverse('tasklog:detail', kwargs={'pk': task.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Issue SSL')
        self.assertContains(response, 'approved:issue_ssl')

    def test_task_filter_by_status(self):
        self.client.login(username='admin', password='pass12345')
        ServerTask.objects.create(title='Good task', status=ServerTask.Status.SUCCESS, created_by=self.user)
        ServerTask.objects.create(title='Bad task', status=ServerTask.Status.FAILED, created_by=self.user)
        response = self.client.get(reverse('tasklog:index'), {'status': ServerTask.Status.FAILED})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Bad task')
        self.assertNotContains(response, 'Good task')
