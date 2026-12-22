import csv
from datetime import timedelta

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group
from django.db.models import Count
from django.http import HttpResponse
from django.utils import timezone

from .models import Click, Link


class LinkLiteAdminSite(admin.AdminSite):
    site_header = "LinkLite Administration"
    site_title = "LinkLite Admin"
    index_title = "Operations overview"

    def index(self, request, extra_context=None):
        now = timezone.now()
        today = now.date()
        extra_context = extra_context or {}
        extra_context.update({
            "linklite_stats": {
                "links": Link.objects.count(),
                "clicks": Click.objects.count(),
                "today_links": Link.objects.filter(created_at__date=today).count(),
                "today_clicks": Click.objects.filter(clicked_at__date=today).count(),
                "guest_links": Link.objects.filter(owner_id__isnull=True).count(),
            },
            "top_links": (
                Link.objects.annotate(click_total=Count("clicks"))
                .order_by("-click_total", "-created_at")[:8]
            ),
            "recent_links": Link.objects.order_by("-created_at")[:8],
            "recent_clicks": Click.objects.select_related("link").order_by("-clicked_at")[:8],
        })
        return super().index(request, extra_context)


linklite_admin_site = LinkLiteAdminSite(name="admin")


@admin.register(Link, site=linklite_admin_site)
class LinkAdmin(admin.ModelAdmin):
    list_display = ("code", "short_target", "owner_id", "click_total", "created_at")
    list_filter = ("created_at",)
    search_fields = ("code", "target_url", "owner_id")
    readonly_fields = ("created_at",)
    ordering = ("-created_at",)
    list_per_page = 25
    actions = ("export_links_csv",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_click_total=Count("clicks"))

    @admin.display(description="Destination")
    def short_target(self, obj):
        return obj.target_url if len(obj.target_url) <= 72 else f"{obj.target_url[:69]}..."

    @admin.display(description="Clicks", ordering="_click_total")
    def click_total(self, obj):
        return obj._click_total

    @admin.action(description="Export selected links as CSV")
    def export_links_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="linklite-links.csv"'
        writer = csv.writer(response)
        writer.writerow(["code", "target_url", "owner_id", "created_at", "clicks"])
        for link in queryset.annotate(_click_total=Count("clicks")):
            writer.writerow([link.code, link.target_url, link.owner_id or "", link.created_at, link._click_total])
        return response


@admin.register(Click, site=linklite_admin_site)
class ClickAdmin(admin.ModelAdmin):
    list_display = ("link", "link_code", "clicked_at")
    list_filter = ("clicked_at",)
    search_fields = ("link__code", "link__target_url")
    readonly_fields = ("link", "clicked_at")
    ordering = ("-clicked_at",)
    list_per_page = 25

    @admin.display(description="Code", ordering="link__code")
    def link_code(self, obj):
        return obj.link.code

    def has_add_permission(self, request):
        return False


linklite_admin_site.register(Group, GroupAdmin)
linklite_admin_site.register(get_user_model(), UserAdmin)
