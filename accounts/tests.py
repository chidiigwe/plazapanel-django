from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class AccountAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="paneladmin",
            email="admin@example.com",
            password="StrongPass123!",
        )

    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response.url)

    def test_login_works(self):
        response = self.client.post(
            reverse("accounts:login"),
            {"username": "paneladmin", "password": "StrongPass123!"},
            follow=True,
        )
        self.assertContains(response, "Control Panel")

    def test_profile_update_requires_login(self):
        response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(response.status_code, 302)

    def test_profile_update_saves(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse("accounts:profile"),
            {
                "username": "paneladmin",
                "first_name": "Panel",
                "last_name": "Admin",
                "email": "panel@example.com",
            },
            follow=True,
        )
        self.assertContains(response, "Profile updated successfully")
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "panel@example.com")

    def test_logout_is_post_only(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse("accounts:logout"))
        self.assertEqual(response.status_code, 405)
