from django.urls import include, path
from rest_framework.routers import DefaultRouter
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
    path("api/", include(router.urls)),
    path("<str:code>/", views.redirect_link, name="redirect_link"),
]
