# Trips

Django ORM transactions and DRF validation keep booking, history and pending events consistent. This product service owns the trips database.

## Storage and API

POST /trips accepts pickup and destination, a bearer access token and an Idempotency-Key. The rider UUID comes from the token. A unique constraint on rider and key serializes competing creates. Return 202 with the trip, or 409 for a different payload on replay. GET /trips lists the caller's latest 50 trips. POST /trips/quote supplies a signed distance and demand price. Trips stores the final fare when the request is created. See [pricing and offers](offers.md).

## Events and failure handling

Commit the REQUESTED trip, append-only trip event and pending trips.v1 outbox entry keyed by trip UUID together. A failed write rolls back all three. Retry a lost response with the same key. The relay publishes trip.requested using the saved event ID. The [dispatch worker](dispatch.md) consumes the request and offers it to an online driver for acceptance. Monitor response status and latency at the Phase 1 goal of 100 requests/s, plus outstanding outbox rows.

## Day 8 design

A rider can cancel their own trip until it starts. Lock the row before checking state. Repeated cancellations return the cancelled trip without another event. A separate worker publishes the earliest unsent event per trip to Redpanda. Keep the same event ID during retries. Staff have read-only access to trips, history and pending delivery in a separate admin.

The local relay holds PostgreSQL row locks for a bounded publish attempt instead of storing lease timestamps. It skips locked rows and excludes events with an earlier pending sequence. Each batch contains at most 100 rows. The producer has a two-second message timeout and a three-second flush limit. Monitor transaction time before scaling this approach.
