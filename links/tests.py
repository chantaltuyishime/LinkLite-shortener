import uuid
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .authentication import owner_uuid
from .models import Click, Link


class LinkTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="tester", password="password123")
        self.client.login(username="tester", password="password123")

    @override_settings(SUPABASE_AUTH_CONFIGURED=True, SUPABASE_AUTH_REQUIRED=False)
    def test_local_registration_stores_account_without_supabase_or_email_confirmation(self):
        guest_client = Client()
        email = "new.user@example.com"
        password = "safe-password-123"

        with patch("links.views.supabase_auth_request") as auth_request:
            response = guest_client.post(reverse("register"), {
                "email": email,
                "password": password,
                "confirm_password": password,
            })
            auth_request.assert_not_called()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("dashboard"))
        user = User.objects.get(username=email)
        self.assertEqual(user.email, email)
        self.assertTrue(user.check_password(password))
        self.assertNotEqual(user.password, password)

        guest_client.logout()
        with patch("links.views.supabase_auth_request") as auth_request:
            response = guest_client.post(reverse("login"), {"email": email, "password": password})
            auth_request.assert_not_called()

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("dashboard"))

    def test_create_link_and_redirect_records_click(self):
        link = Link.objects.create(
            code="sample1",
            target_url="https://example.com/",
            owner_id=owner_uuid(self.user),
        )
        response = self.client.get(reverse("redirect_link", args=["sample1"]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Click.objects.filter(link=link).count(), 1)

    def test_user_cannot_view_another_users_link(self):
        link = Link.objects.create(
            code="private1",
            target_url="https://example.com/",
            owner_id=uuid.uuid4(),
        )
        response = self.client.get(reverse("link_detail", args=[link.pk]))
        self.assertEqual(response.status_code, 404)

    def test_duplicate_code_is_rejected_by_database(self):
        Link.objects.create(code="dupe1", target_url="https://example.com/", owner_id=uuid.uuid4())
        with self.assertRaises(Exception):
            Link.objects.create(code="dupe1", target_url="https://example.org/", owner_id=uuid.uuid4())

    def test_guest_can_shorten_a_link_and_get_localhost_url(self):
        guest_client = Client(HTTP_HOST="127.0.0.1:8000", SERVER_PORT="8000")
        response = guest_client.post(reverse("home"), {
            "target_url": "https://example.com/a/long/path",
            "code": "guest1",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "http://localhost:8000/guest1")
        self.assertContains(response, "Link shortened!")
        self.assertTrue(Link.objects.filter(code="guest1", target_url="https://example.com/a/long/path").exists())

    @override_settings(SUPABASE_AUTH_REQUIRED=True)
    def test_guest_can_shorten_without_auth_when_supabase_auth_is_required(self):
        guest_client = Client(HTTP_HOST="127.0.0.1:8000", SERVER_PORT="8000")
        response = guest_client.post(reverse("home"), {
            "target_url": "https://example.com/guest",
            "code": "public1",
        })

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "http://localhost:8000/public1")
        self.assertContains(response, "Simple sharing")
        link = Link.objects.get(code="public1")
        self.assertIsNone(link.owner_id)
        redirect_response = guest_client.get(reverse("redirect_link", args=["public1"]))
        self.assertEqual(redirect_response.status_code, 302)
        self.assertEqual(Click.objects.filter(link=link).count(), 1)

    @override_settings(SHORT_DOMAIN="https://go.example.com")
    def test_short_domain_setting_is_used_for_detail_link(self):
        link = Link.objects.create(
            code="domain1",
            target_url="https://example.com/",
            owner_id=owner_uuid(self.user),
        )

        response = self.client.get(reverse("link_detail", args=[link.pk]))

        self.assertContains(response, "https://go.example.com/domain1")
