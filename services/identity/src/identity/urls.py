import base64
import hashlib
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from django.contrib import admin
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.http import HttpRequest, JsonResponse
from django.urls import path
from django.views.decorators.cache import never_cache
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from .models import DriverApplication, RefreshSession, Rider

PRIVATE_KEY = base64.b64decode(os.environ["JWT_PRIVATE"])


class Credentials(serializers.Serializer[dict[str, Any]]):
    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    password = serializers.CharField(trim_whitespace=False, max_length=256, write_only=True)

    def validate_username(self, value: str) -> str:
        name = Rider.normalize_username(value)
        if len(name) > 150:
            raise serializers.ValidationError("Username is too long.")
        UnicodeUsernameValidator()(name)
        return name


@api_view(["POST"])
def register(request: Request) -> Response:
    form = Credentials(data=request.data)
    form.is_valid(raise_exception=True)
    name = form.validated_data["username"]
    password = form.validated_data["password"]
    try:
        validate_password(password, Rider(username=name))
    except ValidationError as exc:
        return Response({"password": exc.messages}, status=400)
    try:
        with transaction.atomic():
            rider = Rider.objects.create_user(username=name, password=password)
    except IntegrityError:
        return Response({"detail": "Username already taken."}, status=409)
    return Response({"id": str(rider.pk), "username": rider.username}, status=201)


@never_cache
@api_view(["POST"])
def login(request: Request) -> Response:
    form = Credentials(data=request.data)
    form.is_valid(raise_exception=True)
    rider = authenticate(**form.validated_data)
    if rider is None:
        return Response({"detail": "Invalid username or password."}, status=401)
    return issue(rider.pk, datetime.now(UTC) + timedelta(days=7))


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def issue(rider_id: uuid.UUID, expiry: datetime) -> Response:
    now = datetime.now(UTC)
    refresh = secrets.token_urlsafe(48)
    token = jwt.encode(
        {
            "sub": str(rider_id),
            "iss": "identity",
            "aud": ["trips", "identity", "payments"],
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "jti": str(uuid.uuid4()),
        },
        PRIVATE_KEY,
        algorithm="RS256",
    )
    RefreshSession.objects.create(rider_id=rider_id, digest=digest(refresh), expires_at=expiry)
    return Response({"access": token, "refresh": refresh, "expires_in": 900})


class RefreshInput(serializers.Serializer[dict[str, Any]]):
    refresh = serializers.CharField(max_length=128, trim_whitespace=False)


@never_cache
@api_view(["POST"])
@transaction.atomic
def rotate(request: Request, logout: bool = False) -> Response:
    form = RefreshInput(data=request.data)
    form.is_valid(raise_exception=True)
    session = (
        RefreshSession.objects.select_for_update()
        .filter(digest=digest(form.validated_data["refresh"]))
        .first()
    )
    if session is None:
        return (
            Response(status=204) if logout else Response({"detail": "Sign in again."}, status=401)
        )
    session.delete()
    if logout:
        return Response(status=204)
    if session.expires_at <= datetime.now(UTC) or not session.rider.is_active:
        return Response({"detail": "Sign in again."}, status=401)
    return issue(session.rider.pk, session.expires_at)


class ApplicationForm(serializers.Serializer[dict[str, Any]]):
    category = serializers.ChoiceField(choices=("STANDARD", "XL"), default="STANDARD")
    licence_ref = serializers.RegexField(r"^DEMO-DL-[A-Z0-9]{4,12}\Z")
    registration_ref = serializers.RegexField(r"^DEMO-RC-[A-Z0-9]{4,12}\Z")
    vehicle = serializers.CharField(max_length=80)
    plate = serializers.RegexField(r"^[A-Za-z0-9][A-Za-z0-9 -]{2,15}$")


@never_cache
@api_view(["GET", "POST"])
def driver(request: Request) -> Response:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    try:
        if scheme.lower() != "bearer":
            raise ValueError
        claims = jwt.decode(
            token,
            base64.b64decode(os.environ["JWT_PUBLIC"]),
            algorithms=["RS256"],
            issuer="identity",
            audience="identity",
            options={"require": ["sub", "exp", "iat"]},
        )
        rider = Rider.objects.get(pk=uuid.UUID(claims["sub"]), is_active=True)
    except (jwt.InvalidTokenError, ValueError, Rider.DoesNotExist):
        return Response({"detail": "Sign in again."}, status=401)
    if request.method == "GET":
        current = DriverApplication.objects.filter(rider=rider).first()
        if current is None or (current.status == "PENDING" and not current.licence_ref):
            return Response({"status": "NOT_APPLIED"})
        return Response(
            {
                "status": current.status,
                "category": current.category,
                "documents_checked": current.licence_checked and current.registration_checked,
            }
        )
    application = ApplicationForm(data=request.data)
    application.is_valid(raise_exception=True)
    record, created = DriverApplication.objects.get_or_create(
        rider=rider,
        defaults={
            **application.validated_data,
            "plate": application.validated_data["plate"].upper(),
        },
    )
    if not created and not DriverApplication.objects.filter(
        pk=record.pk, status="PENDING", licence_ref=""
    ).update(**application.validated_data):
        return Response({"detail": "Application already submitted."}, status=409)
    return Response({"status": record.status}, status=201)


def health(request: HttpRequest) -> JsonResponse:
    connection.ensure_connection()
    return JsonResponse({"ok": True})


urlpatterns = [
    path("identity/admin/", admin.site.urls),
    path("identity/register", register),
    path("identity/login", login),
    path("identity/refresh", rotate),
    path("identity/logout", rotate, {"logout": True}),
    path("identity/driver", driver),
    path("healthz", health),
]
