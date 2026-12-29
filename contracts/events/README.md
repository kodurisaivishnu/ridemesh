# RideMesh event catalog v1

[Wire schema](v1.schema.json) · [One independent example per event](examples.json) · [Outbox decision](../../docs/adr/0005-outbox.md)

Trips and its dispatch worker publish the seven trip events below. The worker consumes trip.requested. Payments consumes trip.completed and publishes outcomes to payments.v1. Trips projects the outcomes and notifies both participants. Driver samples currently use authenticated HTTP and expiring Redis keys. Run `uv run pytest contracts` to validate the examples locally. Enable JSON Schema format checking for UUIDs and timestamps.

Every JSON value contains a unique UUID `event_id`, integer `schema_version` 1, UTC `occurred_at` ending in Z, `event_type` and `data`. Preserve the ID and timestamp on retries. Use UUID strings for entity IDs, decimal degrees for coordinates and nonnegative integers in minor currency units for money. For example, 22000 INR minor units represent ₹220. Ignore unknown fields. A new required field or incompatible meaning needs a new version and a consumer migration.

| Event type | Producer | Consumers | Required data |
| --- | --- | --- | --- |
| trip.requested | Trips | Dispatch, Realtime | trip_id, rider_id, pickup, destination, fare_minor, currency |
| trip.matched | Trips API | Realtime | trip_id, driver_id |
| trip.requeued | Trips dispatch worker | Realtime | trip_id, driver_id of the released driver |
| trip.driver_arriving | Trips | Realtime | trip_id, driver_id |
| trip.started | Trips | Realtime | trip_id, driver_id |
| trip.completed | Trips | Payments, Dispatch, Realtime | trip_id, rider_id, driver_id, fare_minor, currency |
| trip.cancelled | Trips | Dispatch, Realtime | trip_id, cancelled_by |
| driver.location | Realtime | Location, Realtime | driver_id, position |
| driver.availability | Dispatch | Location, Realtime | driver_id, available |
| payment.captured | Payments | Trips | trip_id, payment_id, amount_minor, currency |
| payment.refunded | Payments | Trips | trip_id, payment_id, amount_minor, currency |
| payment.failed | Payments | Trips | trip_id, payment_id, error_code |

## Routing

- Send trip events to `trips.v1` and payment events to `payments.v1`. Key both by the UTF-8 trip ID. Keeping trip transitions together gives partition order within the trip stream. The worker records the assignment under the trip lock. A database constraint prevents a second active assignment for the same driver.
- Send GPS samples to `driver.location.v1` and availability to `driver.availability.v1`. Key both by driver ID because an idle driver has no trip. Order across topics is undefined. Discard stale GPS samples and check availability separately.
- The local dispatch-v1 group records request IDs in PostgreSQL. Malformed envelopes are recorded by partition and offset in Trips admin. The planned multi-service design uses a group per consumer. Retain the original key and event ID during bounded retries and dead-letter replay. Recheck state before applying late messages.


## Live offer protocol

OFFERED is a temporary reservation in PostgreSQL. The browser receives a refresh notification over /live and fetches the offer from GET /trips/availability. Only acceptance writes trip.matched. A decline or timeout releases an unaccepted offer without a durable match event. A pre-pickup disconnect after acceptance appends trip.requeued before another driver can accept. The same trip can therefore emit multiple trip.matched events with distinct IDs. Use the trip event sequence for ordering and the event ID for deduplication.

Scheduled rides publish `trip.requested` at booking. Optional `scheduled_at` is the UTC search start and `promo` records the demo code. The fare is already discounted. Dispatch uses its stored trip and waits until the scheduled time before offering it. Replays cannot reset the window.

The current trip.requested payload includes category (STANDARD or XL). Older events default to STANDARD. Dispatch reads category from the committed trip.

Multi-stop bookings include ordered intermediate coordinates in `trip.requested.data.stops`. A completed ride carries only the confirmed `stop_count` for settlement. Payments treats older events without this field as zero stops. Confirmation uses the Trips API and live notifications.

Pooled bookings set `pool` on `trip.requested`. The two seats retain distinct trip IDs, event sequences and settlement records. Both completion events carry a single seat fare. Neither payload contains the other rider’s account details.

Weekly bookings produce one trip.requested event per ride. Each has its own trip ID, scheduled start and per-ride fare. The optional repeat_count describes the total number booked. Consumers must process each event once and leave schedule creation to Trips.
