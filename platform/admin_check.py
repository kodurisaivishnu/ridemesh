"""Exercise staff views with temporary records in the selected service transaction."""

from typing import Any
from uuid import uuid4

import django

django.setup()

from django.apps import apps  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import transaction  # noqa: E402
from django.test import Client  # noqa: E402


def main() -> None:
    with transaction.atomic():
        user = get_user_model().objects.create(
            username="review_" + uuid4().hex, is_superuser=True, is_staff=True
        )
        client = Client(HTTP_HOST="localhost")
        client.force_login(user)
        if apps.is_installed("identity"):
            model = apps.get_model("identity", "DriverApplication")
            record = model.objects.create(
                rider=user,
                vehicle="Demo",
                plate="DEMO 123",
                category="XL",
                licence_ref="DEMO-DL-TEST",
                registration_ref="DEMO-RC-TEST",
            )
            path = f"/identity/admin/identity/driverapplication/{record.pk}/change/"
            form = {"status": "APPROVED", "licence_checked": "on"}
            denied = client.post(path, form)
            record.refresh_from_db()
            if record.status != "PENDING" or b"Review both" not in denied.content:
                raise RuntimeError("Incomplete review was not blocked")
            accepted = client.post(path, {**form, "registration_checked": "on"})
            record.refresh_from_db()
            if accepted.status_code != 302 or record.status != "APPROVED":
                raise RuntimeError("Review failed")
            print("Admin required both document checks before approval.")
        else:
            path = "/trips/admin/trips/trip/"
            view = client.get(path, {"category__exact": "XL"})
            if (
                view.status_code != 200
                or b"Gross fares" not in view.content
                or b"Mean time to match" not in view.content
            ):
                raise RuntimeError("Missing analytics")
            model = apps.get_model("trips", "Trip")
            row = model.objects.create(
                rider_id=uuid4(),
                request_key=uuid4().hex,
                pickup={},
                destination={},
                fare_minor=120000,
                currency="INR",
                risk_reason="Test signal",
            )
            payload = {"action": "review_flags", "_selected_action": str(row.pk), "index": "0"}
            viewer: Any = get_user_model().objects.create(
                username="readonly_" + uuid4().hex, is_staff=True
            )
            permission = apps.get_model("auth", "Permission").objects.get(
                content_type__app_label="trips", codename="view_trip"
            )
            viewer.user_permissions.add(permission)
            client.force_login(viewer)
            client.post(path, payload)
            row.refresh_from_db()
            if row.risk_reviewed:
                raise RuntimeError("Read-only staff could review flags")
            client.force_login(user)
            client.post(path, payload)
            row.refresh_from_db()
            if not row.risk_reviewed:
                raise RuntimeError("Review action failed")
            print("Filtered analytics and staff review permissions passed.")
        transaction.set_rollback(True)


if __name__ == "__main__":
    main()
