import json
import uuid
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .authentication import owner_uuid
from .models import Click, Link


class SplitApiTests(TestCase):
    def test_guest_can_create_a_short_link_through_the_api(self):
        response = self.client.post(
            reverse("api_shorten"),
            data=json.dumps({
                "target_url": "example.com/long/path",
                "code": "guestapi",
            }),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["short_url"], "http://testserver/guestapi")
        link = Link.objects.get(code="guestapi")
        self.assertIsNone(link.owner_id)

        redirect_response = self.client.get(reverse("redirect_link", args=["guestapi"]))
        self.assertEqual(redirect_response.status_code, 302)
        self.assertEqual(Click.objects.filter(link=link).count(), 1)

    def test_guest_shortening_api_returns_validation_errors(self):
        response = self.client.post(
            reverse("api_shorten"),
            data=json.dumps({"target_url": "javascript:alert(1)", "code": "bad code"}),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.json())
        self.assertFalse(Link.objects.exists())

    def test_dashboard_returns_filtered_links_and_account_totals(self):
        user = User.objects.create_user(username="dashboard@example.com", password="password123")
        owner_id = owner_uuid(user)
        first = Link.objects.create(
            code="dashone",
            target_url="https://example.com/one",
            owner_id=owner_id,
        )
        second = Link.objects.create(
            code="dashtwo",
            target_url="https://example.com/two",
            owner_id=owner_id,
        )
        Link.objects.create(
            code="otherone",
            target_url="https://example.com/other",
            owner_id=uuid.uuid4(),
        )
        Click.objects.create(link=first)
        Click.objects.create(link=first)
        Click.objects.create(link=second)
        self.client.force_login(user)

        response = self.client.get(reverse("api_dashboard"), {"q": "dash", "sort": "clicks"})

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["total_links"], 2)
        self.assertEqual(payload["total_clicks"], 3)
        self.assertEqual(payload["count"], 2)
        self.assertEqual([link["code"] for link in payload["results"]], ["dashone", "dashtwo"])
        self.assertEqual(payload["results"][0]["short_url"], "http://testserver/dashone")

    def test_local_signup_login_me_and_logout_use_session_auth(self):
        client = Client(enforce_csrf_checks=True)
        csrf = client.get(reverse("api_csrf")).json()["csrfToken"]
        response = client.post(
            reverse("api_register"),
            data=json.dumps({
                "email": "new.user@example.com",
                "password": "safe-password-123",
                "confirm_password": "safe-password-123",
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )

        self.assertEqual(response.status_code, 201)
        self.assertTrue(User.objects.get(username="new.user@example.com").check_password("safe-password-123"))
        self.assertEqual(client.get(reverse("api_me")).status_code, 200)

        csrf = client.get(reverse("api_csrf")).json()["csrfToken"]
        logout_response = client.post(
            reverse("api_logout"),
            data="{}",
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(logout_response.status_code, 204)
        self.assertEqual(client.get(reverse("api_me")).status_code, 403)

        csrf = client.get(reverse("api_csrf")).json()["csrfToken"]
        login_response = client.post(
            reverse("api_login"),
            data=json.dumps({
                "email": "new.user@example.com",
                "password": "safe-password-123",
            }),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(login_response.status_code, 200)
        self.assertEqual(client.get(reverse("api_me")).status_code, 200)

    @override_settings(SUPABASE_AUTH_REQUIRED=True, SUPABASE_AUTH_CONFIGURED=True)
    def test_supabase_login_returns_a_bearer_token(self):
        client = Client(enforce_csrf_checks=True)
        with patch("links.api.supabase_auth_request", return_value={
            "access_token": "test-access-token",
            "refresh_token": "test-refresh-token",
            "user": {"id": str(uuid.uuid4()), "email": "user@example.com"},
        }) as auth_request:
            response = client.post(
                reverse("api_login"),
                data=json.dumps({"email": "user@example.com", "password": "safe-password"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["access_token"], "test-access-token")
        self.assertEqual(response.json()["refresh_token"], "test-refresh-token")
        auth_request.assert_called_once_with(
            "token?grant_type=password",
            {"email": "user@example.com", "password": "safe-password"},
        )

    @override_settings(SUPABASE_AUTH_REQUIRED=True, SUPABASE_AUTH_CONFIGURED=True)
    def test_supabase_refresh_rotates_session_tokens(self):
        response_data = {
            "access_token": "new-access-token",
            "refresh_token": "new-refresh-token",
            "user": {"id": str(uuid.uuid4()), "email": "user@example.com"},
        }
        with patch("links.api.supabase_auth_request", return_value=response_data) as auth_request:
            response = self.client.post(
                reverse("api_refresh"),
                data=json.dumps({"refresh_token": "old-refresh-token"}),
                content_type="application/json",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["access_token"], "new-access-token")
        self.assertEqual(response.json()["refresh_token"], "new-refresh-token")
        auth_request.assert_called_once_with(
            "token?grant_type=refresh_token",
            {"refresh_token": "old-refresh-token"},
        )

    def test_supabase_bearer_authentication_resolves_current_user(self):
        user_id = str(uuid.uuid4())
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Bearer test-access-token")

        with patch("links.authentication.supabase_auth_request", return_value={
            "id": user_id,
            "email": "user@example.com",
        }):
            response = client.get(reverse("api_me"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["id"], user_id)
        self.assertEqual(response.json()["user"]["email"], "user@example.com")
