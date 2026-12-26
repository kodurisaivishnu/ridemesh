# Scheduling, discounts and reporting

[User guide](../planning-guide.md) · [Trips API](../../contracts/openapi/trips.yaml) · [Events](../../contracts/events/README.md)

## Booking and pricing

Migration 0007 adds an indexed, nullable scheduled time, a promotion field and one saved landmark per rider and slot. Immediate bookings omit the time. The browser converts local input to UTC. API clients should send an ISO 8601 timestamp with an offset.

Send the same pickup, destination, optional promo and optional scheduled_at to POST /trips/quote and POST /trips. The signed token binds these fields, price and rider for 60 seconds. The server computes the discount after the demand multiplier, rounding to the nearest paisa and capping at 5,000 paise. Payment settlement and refunds use the resulting fare. An identical booking retry reuses the original idempotency key even after the scheduled time. Changing a route, promotion or time with that key returns 409.

## Dispatch ownership

Booking commits SCHEDULED and trip.requested together. Consumption sets dispatch_ready only after checking the local event. Each dispatch pass locks up to 100 due rows in scheduled order, skipping locked rows. It changes them to REQUESTED and sets search_until to scheduled_at plus five minutes. The offer query still checks the deadline. Cancellation locks the same trip. Repeated activation and event replay cannot renew an expired search.

The current time determines the demand preview for a future ride. No future supply prediction or advance driver reservation is attempted. If a worker misses the entire window, the request remains visible with an expired deadline and cannot receive offers.

## Ownership and reporting

| Endpoint | Scope |
| --- | --- |
| GET or POST /trips/places | Read or replace the authenticated rider's Home or Work landmark. Send null as landmark to clear a slot. |
| GET /trips/export | Stream the authenticated rider's full CSV in batches of 500. Exclude review and case text. |
| GET /trips/performance | Approved driver's completed trips, scheduled completions, gross and average fares in paise, and refund count. |

The payment status projection can lag the receipt. The average is null before the first completed ride. Gross figures include refunded rides. Payment journals remain the source for net earnings. The operator runs the health check on demand. It does not send external alerts.
