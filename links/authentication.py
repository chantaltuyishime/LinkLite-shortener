import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed


class SupabaseUser:
    """Small Django-compatible identity backed by a verified Supabase user."""
    is_authenticated = True
    is_active = True
    is_anonymous = False
    is_staff = False
    is_superuser = False

    def __init__(self, user_data):
        self.id = str(user_data.get("id", ""))
        self.pk = self.id
        self.email = user_data.get("email", "")
        metadata = user_data.get("user_metadata") or {}
        self.username = metadata.get("username") or self.email
        self.user_data = user_data

    def __str__(self):
        return self.email or self.id


def owner_uuid(user):
    """Use the Supabase UUID, or a stable UUID for local Django-only accounts."""
    try:
        return uuid.UUID(str(user.pk))
    except (ValueError, TypeError, AttributeError):
        return uuid.uuid5(uuid.NAMESPACE_URL, f"linklite-local-user:{user.pk}")


def supabase_auth_request(path, payload=None, access_token=None):
    if not settings.SUPABASE_URL or not settings.SUPABASE_ANON_KEY:
        raise RuntimeError("Supabase Auth is not configured. Set SUPABASE_URL and SUPABASE_ANON_KEY in .env.")
    headers = {"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    request = Request(
        f"{settings.SUPABASE_URL}/auth/v1/{path.lstrip('/')}",
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )
    try:
        with urlopen(request, timeout=12) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        try:
            body = json.loads(error.read().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            body = {}
        message = body.get("msg") or body.get("message") or body.get("error_description") or body.get("error")
        raise ValueError(message or "Supabase could not complete the authentication request.") from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Could not reach Supabase Auth. Check the project URL and your internet connection.") from error


class SupabaseAdminAuthenticationBackend(BaseBackend):
    """Authenticate explicitly allowlisted Supabase users for Django admin."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        email = str(username or kwargs.get("email") or "").strip().lower()
        if not email or not isinstance(password, str) or not password:
            return None

        superuser_emails = {
            item.strip().lower()
            for item in getattr(settings, "DJANGO_SUPERUSER_EMAILS", "").split(",")
            if item.strip()
        }
        if email not in superuser_emails:
            return None
        if not settings.SUPABASE_AUTH_CONFIGURED:
            return None

        try:
            result = supabase_auth_request(
                "token?grant_type=password",
                {"email": email, "password": password},
            )
        except (ValueError, RuntimeError):
            return None

        user_data = result.get("user") or {}
        if str(user_data.get("email", "")).strip().lower() != email:
            return None

        User = get_user_model()
        user, _ = User.objects.get_or_create(
            username=email,
            defaults={"email": email, "is_staff": True, "is_superuser": True},
        )
        user.email = email
        user.is_active = True
        user.is_staff = True
        user.is_superuser = True
        if not user.has_usable_password():
            user.set_unusable_password()
        user.save(
            update_fields=["email", "is_active", "is_staff", "is_superuser", "password"]
        )
        return user

    def get_user(self, user_id):
        User = get_user_model()
        try:
            return User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return None


class SupabaseSessionMiddleware:
    """Expose identities authenticated by Supabase through Django's request.user."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user_data = request.session.get("supabase_user")
        if user_data and user_data.get("id"):
            request.user = SupabaseUser(user_data)
        return self.get_response(request)


class SupabaseBearerAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.lower().startswith("bearer "):
            return None
        token = header.split(None, 1)[1].strip()
        try:
            data = supabase_auth_request("user", access_token=token)
        except (ValueError, RuntimeError) as error:
            raise AuthenticationFailed(str(error)) from error
        if not data.get("id"):
            raise AuthenticationFailed("Invalid Supabase access token.")
        return SupabaseUser(data), token
