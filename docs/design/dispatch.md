# Dispatch and live positions

## Scope

Run dispatch as a dedicated worker in the Trips deployment for the first local version. The worker owns the Kafka inbox and matching queue. Trips owns all state transitions so assignment, history and the outgoing event can share one database transaction. Keep position lookup in an independent module. Extract separate services when their scaling needs are measured.

## Data and failure handling

- Consume trips.v1 from the earliest available offset. Persist the event ID and enqueue a recent trip once. Commit the offset only after the database commit. Only REQUESTED trips created in the last five minutes are eligible. Keep demo drivers offline during load tests.
- Index online drivers by H3 cell in Redis with short-lived membership. Drivers choose whether to send a simulated landmark or browser location. Verify approval with Identity. Share a position only with the assigned rider during an active trip.
- Search neighboring cells, sort by distance and exclude the rider. Serialize competing updates on the trip. A partial unique index enforces one active trip per driver. Going online enables [time-limited offers](offers.md). The driver must explicitly accept.
- Advance a matched trip through arrival, start and completion using the assigned driver's identity. When an event cannot be parsed, quarantine its Kafka coordinates and reason for inspection.
- Exercise stale positions, wrong users, competing rides, replayed messages and broker interruption. Track delivery backlog, request latency and matching delay.

## Process and data boundaries

| Component | Responsibility |
| --- | --- |
| Identity API | Verify application status on each driver call |
| Trips API | Validate access, report nearby counts, handle position updates and enforce ownership |
| trip-relay | Publish committed trip events to trips.v1 in sequence |
| dispatch | Process batches of up to 250 Kafka records and match pending trips |
| PostgreSQL | Store the durable queue flag, inbox receipts, assignments and transition history |
| Redis | Hold temporary locations and the H3 index |

The consumer validates the envelope identifiers, version and partition key. It looks up the locally committed request by ID and reads the authoritative route from Trips. It ignores other event types. A failed database transaction leaves offsets uncommitted. Reprocessing skips received IDs. The worker restarts on process failure. Invalid envelopes and unknown requests leave a reason, partition and offset in Rejected records. Inspect them while the original records are still retained by the broker.

## Candidate selection

The first local implementation uses H3 resolution 8 and scans five rings. Redis sorted sets use expiry time as score, which lets the worker skip expired members. This implements the cell buckets from ADR-0006 with sorted sets in place of GEO sets. A Lua script moves membership and writes the point together. Querying the current point removes stale candidates. A driver sample expires 20 seconds after receipt. Redis keeps a timestamp watermark for 60 seconds. Samples older than 20 seconds, over three seconds ahead, or no newer than the watermark return 409.

The worker checks great-circle distance within 1,500 m and ranks by distance, breaking ties by UUID. It excludes the requesting rider and already assigned drivers. A database row lock serializes trip transitions and a conditional unique constraint protects each active driver. Redis availability and the PostgreSQL commit are separate operations. A disconnect during assignment can leave an active ride without tracking.

## Offers and operational limits

A declined or expired offer goes to the next eligible candidate. A driver can hold only one outstanding offer or active assignment. A lost position before pickup triggers reassignment. During IN_PROGRESS, the same driver reconnects. The five-minute search window resets when an accepted driver is released before pickup. A previous driver stays excluded for the rest of that trip.

The shared React app uses WebSocket notifications, HTTP state refreshes and periodic polling. Monitor worker lag with `make rpk args="group describe dispatch-v1"`. The dispatch health check waits for Kafka partition assignment and a recent worker heartbeat. Tests and code locations are in the [offers design](offers.md).
