"""Participant-only receipts, driver earnings and rider-initiated mock operations."""

import base64
import os
from typing import Any
from uuid import UUID

import jwt
from flask import Flask, Response, g, jsonify, request
from sqlalchemy import text

from .db import engine
from .settlement import refund, split

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 4096
PUBLIC_KEY = base64.b64decode(os.environ["JWT_PUBLIC"])


@app.before_request
def authenticate() -> Response | None:
    if request.path == "/healthz":
        return None
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    try:
        if scheme.lower() != "bearer":
            raise ValueError
        claims = jwt.decode(
            token,
            PUBLIC_KEY,
            algorithms=["RS256"],
            issuer="identity",
            audience="payments",
            options={"require": ["sub", "iat", "exp"]},
        )
        g.user = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return error("Sign in again.", 401)
    return None


@app.after_request
def private(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


def error(detail: str, code: int) -> Response:
    response = jsonify(detail=detail)
    response.status_code = code
    return response


def receipt(p: dict[str, Any]) -> dict[str, Any]:
    _, driver, fee = split(p["amount"])
    return {
        "trip_id": p["trip_id"],
        "payment_id": p["id"],
        "status": p["status"],
        "fare_minor": p["amount"],
        "currency": "INR",
        "driver_minor": driver,
        "fee_minor": fee,
        "attempts": p["attempts"],
        "error_code": p["error_code"],
        "captured_at": p["captured_at"],
        "refunded_at": p["refunded_at"],
    }


@app.get("/healthz")
def health() -> Response:
    with engine().connect() as conn:
        conn.execute(text("SELECT 1 FROM payments LIMIT 1"))
    return jsonify(ok=True)


@app.get("/payments")
def overview() -> Response:
    with engine().connect() as conn:
        args = {"user": g.user}
        rows = conn.execute(
            text("""SELECT *,rider_id=:user AS is_rider FROM payments
            WHERE rider_id=:user OR driver_id=:user ORDER BY created_at DESC LIMIT 100"""),
            args,
        )
        rides: list[dict[str, Any]] = []
        earnings: list[dict[str, Any]] = []
        for p in rows.mappings():
            (rides if p["is_rider"] else earnings).append(receipt(dict(p)))
        totals = (
            conn.execute(
                text("""SELECT
            coalesce(sum(driver) FILTER(WHERE operation='CAPTURE'),0) AS earned,
            coalesce(-sum(driver) FILTER(WHERE operation='REFUND'),0) AS reversed,
            coalesce(sum(driver),0) AS net
            FROM journal j JOIN payments p ON p.id=j.payment_id WHERE p.driver_id=:user"""),
                args,
            )
            .mappings()
            .one()
        )
    return jsonify(rides=rides, earnings=earnings, totals={k: int(v) for k, v in totals.items()})


@app.get("/payments/<uuid:trip>")
def detail(trip: UUID) -> Response:
    with engine().connect() as conn:
        row = (
            conn.execute(
                text("""SELECT * FROM payments WHERE trip_id=:trip
            AND (rider_id=:user OR driver_id=:user)"""),
                {"trip": trip, "user": g.user},
            )
            .mappings()
            .first()
        )
        return jsonify(receipt(dict(row))) if row else error("Receipt not found.", 404)


@app.post("/payments/<uuid:trip>/<operation>")
def change(trip: UUID, operation: str) -> Response:
    if operation not in {"refund", "retry"}:
        return error("Unknown operation.", 404)
    with engine().begin() as conn:
        p = (
            conn.execute(
                text("""SELECT * FROM payments WHERE trip_id=:trip
            AND rider_id=:user FOR UPDATE"""),
                {"trip": trip, "user": g.user},
            )
            .mappings()
            .first()
        )
        if p is None:
            return error("Receipt not found.", 404)
        if operation == "refund":
            if p["status"] not in ("CAPTURED", "REFUNDED"):
                return error("Only captured fares can be refunded.", 409)
            refund(conn, dict(p))
        elif p["status"] == "FAILED":
            conn.execute(
                text("""UPDATE payments SET status='PENDING',attempts=0,
                next_try=now(),error_code=NULL WHERE id=:id"""),
                {"id": p["id"]},
            )
        elif p["status"] == "REFUNDED":
            return error("Refunded fares cannot be retried.", 409)
        row = (
            conn.execute(text("SELECT * FROM payments WHERE id=:id"), {"id": p["id"]})
            .mappings()
            .one()
        )
        return jsonify(receipt(dict(row)))
