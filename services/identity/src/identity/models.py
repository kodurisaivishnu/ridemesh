from __future__ import annotations

import uuid
from datetime import datetime

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


class Rider(AbstractUser):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )


class RefreshSession(models.Model):
    rider: models.ForeignKey[Rider, Rider] = models.ForeignKey(Rider, on_delete=models.CASCADE)
    digest: models.CharField[str, str] = models.CharField(unique=True, max_length=64)
    expires_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(db_index=True)


class DriverApplication(models.Model):
    category: models.CharField[str, str] = models.CharField(
        max_length=10, default="STANDARD", choices=[("STANDARD", "Standard"), ("XL", "XL")]
    )
    licence_ref: models.CharField[str, str] = models.CharField(
        max_length=24, default="", blank=True
    )
    registration_ref: models.CharField[str, str] = models.CharField(
        max_length=24, default="", blank=True
    )
    licence_checked: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    registration_checked: models.BooleanField[bool, bool] = models.BooleanField(default=False)

    def clean(self) -> None:
        super().clean()
        if self.status == "APPROVED" and not (
            self.licence_ref
            and self.registration_ref
            and self.licence_checked
            and self.registration_checked
        ):
            raise ValidationError("Review both demo document references before approval.")

    rider: models.OneToOneField[Rider, Rider] = models.OneToOneField(
        Rider, on_delete=models.CASCADE
    )
    vehicle: models.CharField[str, str] = models.CharField(max_length=80)
    plate: models.CharField[str, str] = models.CharField(max_length=16)
    status: models.CharField[str, str] = models.CharField(
        max_length=12,
        default="PENDING",
        choices=[("PENDING", "Pending"), ("APPROVED", "Approved"), ("REJECTED", "Rejected")],
    )
    submitted_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(auto_now_add=True)
