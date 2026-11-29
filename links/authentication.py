import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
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
