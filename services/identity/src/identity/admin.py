from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.http import HttpRequest

from .models import DriverApplication, Rider

admin.site.register(Rider, UserAdmin)
admin.site.site_header = "RideMesh · Identity"


@admin.register(DriverApplication)
class DriverReview(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("rider", "vehicle", "plate", "submitted_at", "status")
    list_filter = ("status", "category", "licence_checked", "registration_checked")
    search_fields = ("rider__username", "plate")
    readonly_fields = (
        "rider",
        "vehicle",
        "plate",
        "category",
        "licence_ref",
        "registration_ref",
        "submitted_at",
    )

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False
