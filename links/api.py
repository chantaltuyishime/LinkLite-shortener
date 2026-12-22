from functools import wraps

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.core.validators import validate_email
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .authentication import SupabaseUser, owner_uuid, supabase_auth_request
from .models import Click, Link
from .serializers import LinkSerializer
from .views import _create_link_values, _short_base, _short_url


User = get_user_model()


def csrf_for_cookie_auth(view):
    protected_view = csrf_protect(view)

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if settings.SUPABASE_AUTH_REQUIRED:
            return view(request, *args, **kwargs)
        return protected_view(request, *args, **kwargs)

    return wrapped


@ensure_csrf_cookie
@require_GET
def csrf_token(request):
    return JsonResponse({"csrfToken": get_token(request)})


def _account_payload(user):
    return {
        "id": str(user.pk),
        "email": user.email,
        "username": user.username,
    }


def _supabase_enabled():
    return settings.SUPABASE_AUTH_REQUIRED


@csrf_for_cookie_auth
@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def login_api(request):
    email = str(request.data.get("email", "")).strip().lower()
    password = request.data.get("password", "")
    if not email or not isinstance(password, str) or not password:
        return Response({"detail": "Enter your email and password."}, status=status.HTTP_400_BAD_REQUEST)

    if _supabase_enabled():
        if not settings.SUPABASE_AUTH_CONFIGURED:
            return Response(
                {"detail": "Supabase Auth is not configured on the backend."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            result = supabase_auth_request(
                "token?grant_type=password",
                {"email": email, "password": password},
            )
        except (ValueError, RuntimeError) as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        user_data = result.get("user") or {}
        access_token = result.get("access_token")
        if not user_data.get("id") or not access_token:
            return Response(
                {"detail": "Supabase did not return a signed-in user. Check your credentials or email confirmation."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = SupabaseUser(user_data)
        return Response({
            "access_token": access_token,
            "refresh_token": result.get("refresh_token"),
            "user": _account_payload(user),
        })

    user = authenticate(request._request, username=email, password=password)
    if user is None and "@" in email:
        user_record = User.objects.filter(email__iexact=email).first()
        if user_record:
            user = authenticate(
                request._request,
                username=user_record.username,
                password=password,
            )
    if user is None:
        return Response({"detail": "Invalid email or password."}, status=status.HTTP_400_BAD_REQUEST)
    login(request._request, user)
    request._request.session.set_expiry(1209600 if request.data.get("remember_me") else 0)
    return Response({"user": _account_payload(user)})


@csrf_for_cookie_auth
@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def register_api(request):
    email = str(request.data.get("email", "")).strip().lower()
    password = request.data.get("password", "")
    confirm_password = request.data.get("confirm_password", "")

    try:
        validate_email(email)
    except (ValidationError, TypeError):
        return Response({"detail": "Enter a valid email address."}, status=status.HTTP_400_BAD_REQUEST)
    if not isinstance(password, str) or len(password) < 8:
        return Response(
            {"detail": "Use a password with at least 8 characters."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if password != confirm_password:
        return Response({"detail": "The passwords do not match."}, status=status.HTTP_400_BAD_REQUEST)

    if _supabase_enabled():
        if not settings.SUPABASE_AUTH_CONFIGURED:
            return Response(
                {"detail": "Supabase Auth is not configured on the backend."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        try:
            result = supabase_auth_request("signup", {"email": email, "password": password})
        except (ValueError, RuntimeError) as error:
            return Response({"detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)
        user_data = result.get("user") or {}
        access_token = result.get("access_token")
        if access_token and user_data.get("id"):
            user = SupabaseUser(user_data)
            return Response(
                {
                    "access_token": access_token,
                    "refresh_token": result.get("refresh_token"),
                    "user": _account_payload(user),
                },
                status=status.HTTP_201_CREATED,
            )
        return Response({
            "detail": "Email confirmation is enabled in Supabase. Disable it in Supabase Auth settings to allow immediate sign-in.",
        }, status=status.HTTP_400_BAD_REQUEST)

    if User.objects.filter(username__iexact=email).exists():
        return Response(
            {"detail": "An account with that email already exists."},
            status=status.HTTP_400_BAD_REQUEST,
        )
    user = User.objects.create_user(username=email, email=email, password=password)
    login(request._request, user)
    request._request.session.set_expiry(1209600 if request.data.get("remember_me") else 0)
    return Response({"user": _account_payload(user)}, status=status.HTTP_201_CREATED)


@csrf_for_cookie_auth
@api_view(["POST"])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def refresh_api(request):
    refresh_token = request.data.get("refresh_token", "")
    if not isinstance(refresh_token, str) or not refresh_token:
        return Response({"detail": "A refresh token is required."}, status=status.HTTP_400_BAD_REQUEST)
    if not _supabase_enabled() or not settings.SUPABASE_AUTH_CONFIGURED:
        return Response(
            {"detail": "Supabase Auth is not configured on the backend."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    try:
        result = supabase_auth_request(
            "token?grant_type=refresh_token",
            {"refresh_token": refresh_token},
        )
    except (ValueError, RuntimeError) as error:
        return Response({"detail": str(error)}, status=status.HTTP_401_UNAUTHORIZED)
    if not result.get("access_token"):
        return Response({"detail": "Supabase did not return a refreshed session."}, status=status.HTTP_401_UNAUTHORIZED)
    user = SupabaseUser(result.get("user") or {})
    return Response({
        "access_token": result["access_token"],
        "refresh_token": result.get("refresh_token"),
        "user": _account_payload(user),
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_api(request):
    if isinstance(request.user, SupabaseUser):
        try:
            supabase_auth_request("logout", {}, access_token=request.auth)
        except (ValueError, RuntimeError) as error:
            return Response({"detail": str(error)}, status=status.HTTP_502_BAD_GATEWAY)
    else:
        logout(request._request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def current_user_api(request):
    return Response({"user": _account_payload(request.user)})


@api_view(["GET"])
@permission_classes([AllowAny])
def config_api(request):
    return Response({"short_base": _short_base(request)})


@api_view(["POST"])
@permission_classes([AllowAny])
def shorten_api(request):
    owner_id = None
    if request.user.is_authenticated:
        owner_id = owner_uuid(request.user)

    link, error, _, target_url = _create_link_values(
        request.data.get("target_url", ""),
        request.data.get("code", ""),
        owner_id,
    )
    if error:
        return Response({"detail": error}, status=status.HTTP_400_BAD_REQUEST)
    return Response(
        {
            "id": link.pk,
            "code": link.code,
            "target_url": target_url,
            "short_url": _short_url(request, link.code),
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_api(request):
    owner_id = owner_uuid(request.user)
    links = Link.objects.filter(owner_id=owner_id).annotate(click_count=Count("clicks"))
    query = request.query_params.get("q", "").strip()
    if query:
        links = links.filter(Q(code__icontains=query) | Q(target_url__icontains=query))

    sort = request.query_params.get("sort", "newest")
    ordering = {"code": "code", "clicks": "-click_count", "oldest": "id"}.get(sort, "-id")
    links = links.order_by(ordering, "-id")
    page = Paginator(links, 10).get_page(request.query_params.get("page"))
    results = LinkSerializer(page.object_list, many=True, context={"request": request}).data
    for item in results:
        item["short_url"] = _short_url(request, item["code"])

    return Response({
        "total_links": Link.objects.filter(owner_id=owner_id).count(),
        "total_clicks": Click.objects.filter(link__owner_id=owner_id).count(),
        "count": page.paginator.count,
        "page": page.number,
        "num_pages": page.paginator.num_pages,
        "has_previous": page.has_previous(),
        "has_next": page.has_next(),
        "results": results,
    })
