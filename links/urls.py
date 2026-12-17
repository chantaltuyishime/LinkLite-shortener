from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import api
from . import views

router = DefaultRouter()
router.register(r"links", views.LinkViewSet, basename="link")

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", views.login_view, name="login"),
    path("register/", views.register_view, name="register"),
    path("logout/", views.logout_view, name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("links/create/", views.create_link, name="create_link"),
    path("links/<int:pk>/", views.link_detail, name="link_detail"),
    path("api/csrf/", api.csrf_token, name="api_csrf"),
    path("api/config/", api.config_api, name="api_config"),
    path("api/auth/login/", api.login_api, name="api_login"),
    path("api/auth/register/", api.register_api, name="api_register"),
    path("api/auth/refresh/", api.refresh_api, name="api_refresh"),
    path("api/auth/logout/", api.logout_api, name="api_logout"),
    path("api/auth/me/", api.current_user_api, name="api_me"),
    path("api/shorten/", api.shorten_api, name="api_shorten"),
    path("api/dashboard/", api.dashboard_api, name="api_dashboard"),
    path("api/", include(router.urls)),
    path("<str:code>/", views.redirect_link, name="redirect_link"),
]
