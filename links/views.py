import secrets
import string
import uuid

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .authentication import SupabaseUser, owner_uuid, supabase_auth_request
from .models import Click, Link, validate_code
from .serializers import LinkSerializer


def _short_base(request):
    if settings.SHORT_DOMAIN:
        domain = settings.SHORT_DOMAIN
        if "://" not in domain:
            domain = f"{request.scheme}://{domain}"
        return domain.rstrip("/")

    host = request.get_host()
    if host.startswith("[") and "]" in host:
        closing_bracket = host.index("]")
        hostname = host[1:closing_bracket].lower()
        host_suffix = host[closing_bracket + 1:]
    else:
        hostname, separator, port = host.partition(":")
        hostname = hostname.lower()
        host_suffix = f":{port}" if separator else ""
    if hostname in {"127.0.0.1", "::1", "localhost"}:
        return f"{request.scheme}://localhost{host_suffix}"
    return request.build_absolute_uri("/").rstrip("/")


def _short_url(request, code):
    return f"{_short_base(request)}/{code}"


def _create_link_from_form(request, owner_id):
    code = request.POST.get("code", "").strip()
    target_url = request.POST.get("target_url", "").strip()
    if not target_url.startswith(("https://", "http://")):
        target_url = "https://" + target_url if target_url else target_url
    if not target_url:
        return None, "Enter the destination URL.", code, target_url
    if len(target_url) > 2048:
        return None, "The destination URL must be 2,048 characters or fewer.", code, target_url

    from django.core.validators import URLValidator
    from django.core.exceptions import ValidationError
    try:
        URLValidator(schemes=["http", "https"])(target_url)
    except ValidationError:
        return None, "Enter a valid http or https URL.", code, target_url

    if code:
        try:
            validate_code(code)
        except ValidationError as error:
            return None, error.messages[0], code, target_url
    else:
        for _ in range(5):
            code = _generated_code()
            if not Link.objects.filter(code=code).exists():
                break

    try:
        link = Link.objects.create(code=code, target_url=target_url, owner_id=owner_id)
    except IntegrityError:
        return None, "That short code is already taken. Try another one.", code, target_url
    return link, None, code, target_url


class LinkViewSet(viewsets.ModelViewSet):
    serializer_class = LinkSerializer

    def get_queryset(self):
        return Link.objects.filter(owner_id=owner_uuid(self.request.user)).annotate(click_count=Count("clicks"))

    def perform_create(self, serializer):
        serializer.save(owner_id=owner_uuid(self.request.user))

    @action(detail=True, methods=["get"])
    def analytics(self, request, pk=None):
        link = self.get_object()
        rows = link.clicks.annotate(day=TruncDate("clicked_at")).values("day").annotate(count=Count("id")).order_by("day")
        return Response({
            "link_id": link.id,
            "code": link.code,
            "total_clicks": link.clicks.count(),
            "daily": [{"date": row["day"].isoformat(), "count": row["count"]} for row in rows],
        })


def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    supabase_auth = settings.SUPABASE_AUTH_CONFIGURED
    auth_setup_required = settings.SUPABASE_AUTH_REQUIRED and not supabase_auth
    if request.method != "POST":
        return render(request, "login.html", {"supabase_auth": supabase_auth, "auth_setup_required": auth_setup_required})

    identifier = request.POST.get("email", "").strip()
    password = request.POST.get("password", "")
    remember_me = request.POST.get("remember_me") == "1"
    if auth_setup_required:
        return render(request, "login.html", {
            "supabase_auth": False, "auth_setup_required": True, "email": identifier,
        })
    if supabase_auth:
        try:
            result = supabase_auth_request("token?grant_type=password", {"email": identifier, "password": password})
            user_data = result.get("user") or {}
            if not user_data.get("id") or not result.get("access_token"):
                raise ValueError("Supabase did not return a signed-in user. Check your credentials or email confirmation.")
            request.session.cycle_key()
            request.session["supabase_user"] = user_data
            request.session["supabase_access_token"] = result["access_token"]
            request.session.set_expiry(1209600 if remember_me else 0)
            return redirect("dashboard")
        except (ValueError, RuntimeError) as error:
            return render(request, "login.html", {"error": str(error), "supabase_auth": True, "email": identifier, "remember_me": remember_me})

    user = authenticate(request, username=identifier, password=password)
    if user:
        login(request, user)
        request.session.set_expiry(1209600 if remember_me else 0)
        return redirect("dashboard")
    return render(request, "login.html", {"error": "Invalid username or password.", "email": identifier, "remember_me": remember_me})


def home(request):
    base_context = {
        "short_base": _short_base(request),
        "auth_required": settings.SUPABASE_AUTH_REQUIRED,
    }
    if request.method != "POST":
        return render(request, "home.html", base_context)

    if request.user.is_authenticated:
        owner_id = owner_uuid(request.user)
    elif settings.SUPABASE_AUTH_REQUIRED:
        return render(request, "home.html", {
            **base_context,
            "error": "Sign in to create a short link.",
            "target_url": request.POST.get("target_url", "").strip(),
            "code": request.POST.get("code", "").strip(),
        })
    else:
        owner_id = request.session.get("guest_owner_id")
        if not owner_id:
            owner_id = str(uuid.uuid4())
            request.session["guest_owner_id"] = owner_id

    link, error, code, target_url = _create_link_from_form(request, owner_id)
    if error:
        return render(request, "home.html", {
            **base_context,
            "error": error, "target_url": target_url, "code": code,
        })
    return render(request, "home.html", {
        **base_context,
        "short_url": _short_url(request, link.code),
        "target_url": target_url,
    })


def register_view(request):
    supabase_auth = settings.SUPABASE_AUTH_CONFIGURED
    auth_setup_required = settings.SUPABASE_AUTH_REQUIRED and not supabase_auth
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method != "POST":
        return render(request, "register.html", {"supabase_auth": supabase_auth, "auth_setup_required": auth_setup_required})

    if auth_setup_required:
        return render(request, "register.html", {
            "error": "Supabase Auth setup is incomplete. Add the project's public key to SUPABASE_ANON_KEY in .env, then restart Django.",
            "supabase_auth": False, "auth_setup_required": True,
        })

    email = request.POST.get("email", "").strip().lower()
    password = request.POST.get("password", "")
    confirm_password = request.POST.get("confirm_password", "")
    if not email or "@" not in email:
        return render(request, "register.html", {"error": "Enter a valid email address.", "supabase_auth": supabase_auth, "email": email})
    if len(password) < 8:
        return render(request, "register.html", {"error": "Use a password with at least 8 characters.", "supabase_auth": supabase_auth, "email": email})
    if password != confirm_password:
        return render(request, "register.html", {"error": "The passwords do not match.", "supabase_auth": supabase_auth, "email": email})

    if supabase_auth:
        try:
            result = supabase_auth_request("signup", {"email": email, "password": password})
            user_data = result.get("user") or {}
            if result.get("access_token") and user_data.get("id"):
                request.session.cycle_key()
                request.session["supabase_user"] = user_data
                request.session["supabase_access_token"] = result["access_token"]
                return redirect("dashboard")
            return render(request, "register.html", {
                "success": "Account created. Check your email to confirm it, then sign in.",
                "supabase_auth": True,
            })
        except (ValueError, RuntimeError) as error:
            return render(request, "register.html", {"error": str(error), "supabase_auth": True, "email": email})

    if User.objects.filter(username__iexact=email).exists():
        return render(request, "register.html", {"error": "An account with that email already exists.", "email": email})
    user = User.objects.create_user(username=email, email=email, password=password)
    login(request, user)
    return redirect("dashboard")


@login_required
@require_POST
def logout_view(request):
    if isinstance(request.user, SupabaseUser):
        request.session.pop("supabase_user", None)
        request.session.pop("supabase_access_token", None)
        request.session.flush()
    else:
        logout(request)
    return redirect("login")


@login_required
def dashboard(request):
    owner_id = owner_uuid(request.user)
    links = Link.objects.filter(owner_id=owner_id).annotate(click_count=Count("clicks"))
    query = request.GET.get("q", "").strip()
    if query:
        links = links.filter(Q(code__icontains=query) | Q(target_url__icontains=query))
    sort = request.GET.get("sort", "newest")
    ordering = {"code": "code", "clicks": "-click_count", "oldest": "id"}.get(sort, "-id")
    links = links.order_by(ordering, "-id")
    total_links = Link.objects.filter(owner_id=owner_id).count()
    total_clicks = Click.objects.filter(link__owner_id=owner_id).count()
    page = Paginator(links, 10).get_page(request.GET.get("page"))
    for link in page.object_list:
        link.short_url = _short_url(request, link.code)
    return render(request, "dashboard.html", {
        "page": page, "links": page.object_list, "query": query, "sort": sort,
        "total_links": total_links, "total_clicks": total_clicks,
    })


def _generated_code(length=7):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


@login_required
def create_link(request):
    if request.method != "POST":
        return render(request, "create_link.html", {"short_base": _short_base(request)})
    link, error, code, target_url = _create_link_from_form(request, owner_uuid(request.user))
    if error:
        return render(request, "create_link.html", {
            "error": error, "code": code, "target_url": target_url, "short_base": _short_base(request),
        })
    return redirect("link_detail", pk=link.pk)


@login_required
def link_detail(request, pk):
    link = get_object_or_404(Link, pk=pk, owner_id=owner_uuid(request.user))
    rows = link.clicks.annotate(day=TruncDate("clicked_at")).values("day").annotate(count=Count("id")).order_by("day")
    chart_data = [{"date": row["day"].isoformat(), "count": row["count"]} for row in rows]
    short_url = _short_url(request, link.code)
    return render(request, "link_detail.html", {
        "link": link, "short_url": short_url, "total_clicks": link.clicks.count(), "chart_data": chart_data,
    })


def redirect_link(request, code):
    link = get_object_or_404(Link, code=code)
    Click.objects.create(link=link)
    return redirect(link.target_url)
