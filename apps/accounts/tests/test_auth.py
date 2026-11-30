from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import CustomUser, UserProfile
from apps.accounts.roles import EDITOR

from .factories import PASSWORD, make_user


class AuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("editor@t.test", EDITOR)
        self.url = reverse("accounts:login")

    def test_profile_created_automatically(self):
        self.assertTrue(UserProfile.objects.filter(user=self.user).exists())

    def test_login_with_email_is_case_insensitive(self):
        response = self.client.post(self.url, {"username": "EDITOR@T.TEST", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard:home"))

    def test_email_unique_regardless_of_case(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create(email="Editor@T.test")

    def test_wrong_password_rejected(self):
        response = self.client.post(self.url, {"username": "editor@t.test", "password": "nope"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_inactive_user_cannot_sign_in(self):
        self.user.is_active = False
        self.user.save()
        response = self.client.post(self.url, {"username": "editor@t.test", "password": PASSWORD})
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    @override_settings(LOGIN_MAX_FAILURES=3)
    def test_lockout_after_repeated_failures_blocks_even_correct_password(self):
        for _ in range(3):
            self.client.post(self.url, {"username": "editor@t.test", "password": "bad"})
        response = self.client.post(self.url, {"username": "editor@t.test", "password": PASSWORD})
        self.assertFalse(response.wsgi_request.user.is_authenticated)
        self.assertContains(response, "Too many failed sign-in attempts")

    @override_settings(LOGIN_MAX_FAILURES=3)
    def test_successful_login_resets_failure_count(self):
        for _ in range(2):
            self.client.post(self.url, {"username": "editor@t.test", "password": "bad"})
        self.client.post(self.url, {"username": "editor@t.test", "password": PASSWORD})
        self.client.post(reverse("accounts:logout"))
        for _ in range(2):
            self.client.post(self.url, {"username": "editor@t.test", "password": "bad"})
        response = self.client.post(self.url, {"username": "editor@t.test", "password": PASSWORD})
        self.assertTrue(response.wsgi_request.user.is_authenticated)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("accounts:login"))

    def test_authenticated_user_visiting_login_is_redirected(self):
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(self.url), reverse("dashboard:home"))

    @override_settings(SITE_URL="https://cms.example.com")
    def test_password_reset_email_uses_site_url_not_host_header(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "editor@t.test"}, HTTP_HOST="localhost")
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://cms.example.com/accounts/reset/", mail.outbox[0].body)
        self.assertNotIn("localhost", mail.outbox[0].body)

    def test_password_reset_does_not_reveal_unknown_email(self):
        response = self.client.post(reverse("accounts:password_reset"), {"email": "ghost@t.test"})
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_full_password_reset_flow(self):
        self.client.post(reverse("accounts:password_reset"), {"email": "editor@t.test"})
        link = [line for line in mail.outbox[0].body.splitlines() if "/accounts/reset/" in line][0]
        path = "/" + link.split("://", 1)[1].split("/", 1)[1]
        response = self.client.get(path, follow=True)
        set_url = response.redirect_chain[-1][0]
        response = self.client.post(set_url, {"new_password1": "Brand-New-Pass-77", "new_password2": "Brand-New-Pass-77"})
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Brand-New-Pass-77"))


class OwnAccountTests(TestCase):
    def setUp(self):
        self.user = make_user("me@t.test", EDITOR)
        self.client.force_login(self.user)

    def test_update_profile(self):
        response = self.client.post(reverse("manage:profile"), {"first_name": "Mia", "last_name": "Lee", "job_title": "Editor", "phone": "+1 555", "bio": "Hi"})
        self.assertRedirects(response, reverse("manage:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.get_full_name(), "Mia Lee")
        self.assertEqual(self.user.profile.job_title, "Editor")

    def test_change_password_keeps_session(self):
        response = self.client.post(reverse("manage:password_change"), {
            "old_password": PASSWORD, "new_password1": "Another-Strong-99", "new_password2": "Another-Strong-99",
        })
        self.assertRedirects(response, reverse("manage:profile"))
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)

    def test_change_password_rejects_weak(self):
        response = self.client.post(reverse("manage:password_change"), {
            "old_password": PASSWORD, "new_password1": "12345678", "new_password2": "12345678",
        })
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))
