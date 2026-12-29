from typing import Any

from django.contrib import admin
from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import Coalesce
from django.http import HttpRequest
from django.utils import timezone

from .live import notify
from .models import Outbox, RejectedRecord, Review, SupportCase, Trip, TripEvent

admin.site.site_header = "RideMesh · Trips"


class InspectOnly(admin.ModelAdmin):  # type: ignore[type-arg]
    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


@admin.register(Trip)
class TripAdmin(InspectOnly):
    list_display = (
        "id",
        "rider_id",
        "driver_id",
        "created_at",
        "status",
        "risk_reason",
        "risk_reviewed",
    )
    actions = ("review_flags",)

    def has_review_permission(self, request: HttpRequest) -> bool:
        return admin.ModelAdmin.has_change_permission(self, request)

    @admin.action(permissions=["review"], description="Mark selected risk flags reviewed")
    def review_flags(self, request: HttpRequest, queryset: Any) -> None:
        changed = 0
        for trip in queryset.exclude(risk_reason="").filter(risk_reviewed=False):
            if Trip.objects.filter(pk=trip.pk, risk_reviewed=False).update(risk_reviewed=True):
                self.log_change(request, trip, "Reviewed risk flag")
                changed += 1
        self.message_user(request, f"Reviewed {changed} flagged rides.")

    list_filter = (
        "risk_reason",
        "risk_reviewed",
        "category",
        "status",
        "payment_status",
        "created_at",
    )
    exclude = ("share_key",)
    change_list_template = "admin/analytics.html"

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> Any:
        response = super().changelist_view(request, extra_context)
        if (
            hasattr(response, "context_data")
            and response.context_data
            and "cl" in response.context_data
        ):
            trips = response.context_data["cl"].queryset
            current = timezone.now()
            response.context_data["ops"] = trips.aggregate(
                scheduled=Count("pk", filter=Q(status="SCHEDULED")),
                searching=Count("pk", filter=Q(status="REQUESTED", search_until__gt=current)),
                expired=Count("pk", filter=Q(status="REQUESTED", search_until__lte=current)),
                offered=Count("pk", filter=Q(status="OFFERED")),
                wait=Avg(F("matched_at") - Coalesce("scheduled_at", "created_at")),
            )
            completed = Q(status="COMPLETED")
            metrics = (
                trips.order_by()
                .values("category")
                .annotate(
                    total=Count("pk"),
                    finished=Count("pk", filter=completed),
                    cancelled=Count("pk", filter=Q(status="CANCELLED")),
                    refunded=Count("pk", filter=Q(payment_status="REFUNDED")),
                    gross=Sum("fare_minor", filter=completed, default=0),
                )
                .order_by("category")
            )
            response.context_data["metrics"] = [
                {**row, "rate": 100 * row["finished"] / row["total"], "rupees": row["gross"] / 100}
                for row in metrics
            ]
        return response

    search_fields = ("id", "rider_id")
    ordering = ("-created_at",)


@admin.register(TripEvent)
class HistoryAdmin(InspectOnly):
    list_display = ("event_id", "trip", "sequence", "event_type", "occurred_at")
    search_fields = ("trip__id", "event_id")


@admin.register(Outbox)
class DeliveryAdmin(InspectOnly):
    list_display = ("partition_key", "topic", "sent_at")
    search_fields = ("partition_key",)
    list_filter = (("sent_at", admin.EmptyFieldListFilter),)


@admin.register(RejectedRecord)
class RejectionAdmin(InspectOnly):
    list_display = ("partition", "offset", "reason")


@admin.register(Review)
class ReviewAdmin(InspectOnly):
    list_display = ("trip", "stars", "comment", "created_at")
    list_filter = ("stars",)
    search_fields = ("trip__id", "trip__driver_id")


@admin.register(SupportCase)
class SupportAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("trip", "category", "created_at", "resolved_at")
    list_filter = (("resolved_at", admin.EmptyFieldListFilter), "category")
    ordering = ("-resolved_at", "-created_at")
    search_fields = ("trip__id", "trip__rider_id")
    readonly_fields = ("trip", "category", "message", "created_at", "resolved_at")
    change_list_template = "admin/support.html"

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return (not obj or not obj.resolved_at) and super().has_change_permission(request, obj)

    def save_model(self, request: HttpRequest, obj: SupportCase, form: Any, change: bool) -> None:
        if obj.reply.strip() and SupportCase.objects.filter(pk=obj.pk, resolved_at=None).update(
            reply=obj.reply.strip(), resolved_at=timezone.now()
        ):
            notify(obj.trip.rider_id)

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> Any:
        stats: dict[str, Any] = {}
        if self.has_view_or_change_permission(request):
            stats["open_count"] = SupportCase.objects.filter(resolved_at=None).count()
            stats["closed_count"] = SupportCase.objects.exclude(resolved_at=None).count()
            if ReviewAdmin(Review, self.admin_site).has_view_permission(request):
                stats["rating"] = Review.objects.aggregate(value=Avg("stars"))["value"]
        return super().changelist_view(request, extra_context=stats)
