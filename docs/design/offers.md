# Offers, pricing and live updates

Trips owns one reservation per active driver, including outstanding offers. A driver has 15 seconds to accept. On decline, timeout or loss of availability, dispatch excludes the previous driver and tries another candidate. Lost accepted drivers can be replaced before pickup. During an ongoing ride, reconnect the same driver. Use row locks and the unique driver constraint to serialize decisions.

Issue short-lived signed INR quotes tied to the authenticated rider and route. Charge no money. Keep the accepted fare on the trip through retries and reassignment. Publish lightweight refresh messages after commit. Clients read authoritative state through authenticated APIs and recover from missing notifications by polling.

Exercise 1,000 moving positions against an isolated Redis index. Compare the indexed candidates with an exhaustive distance search so test drivers never receive local rides.

## State transitions

| Current state | Trigger | Next state |
| --- | --- | --- |
| REQUESTED | Eligible driver found | OFFERED, reserved for up to 15 seconds |
| OFFERED | Driver accepts before expiry | MATCHED |
| OFFERED | Decline, expired timer or missing position | REQUESTED, exclude that driver |
| MATCHED or DRIVER_ARRIVING | Driver position disappears | REQUESTED, reset five-minute search and emit trip.requeued |
| MATCHED | Driver heads to pickup | DRIVER_ARRIVING |
| DRIVER_ARRIVING | Driver starts trip | IN_PROGRESS |
| IN_PROGRESS | Driver completes trip | COMPLETED |
| Any pre-start state | Rider cancels | CANCELLED |

The worker checks online positions in Redis. Explicit offline removes a position immediately. Without a heartbeat it expires after 20 seconds. The worker checks expiry on its next pass. A late accept returns 409 even if the worker has not run yet. After pickup the assignment stays with the driver through disconnections. A missed offer can leave a trip waiting when all candidates have been excluded.

## Fare rules

`tariff.py` adds 4,000 paise to 12 rupees per road kilometre for the demo landmarks, with a straight-line fallback for other points, rounding the distance to whole metres and then rounding the fare to the nearest paisa. Count waiting REQUESTED trips created within five minutes in the pickup's H3 resolution-8 cell. Subtract available drivers within 1.5 km, excluding the caller and reservations. Each positive excess request adds 10 percentage points, capped at 50. Missing Redis supply data falls back to the base rate.

`pricing.py` signs the rider ID, route and amount for 60 seconds. The web app refreshes the estimate every 45 seconds. Direct API callers can omit the quote and take the current price. Replaying the same key and route returns the saved trip even after quote expiry. A changed route or invalid quote for a new request returns 409.

## WebSocket contract

The development proxy forwards /live to Traefik. The realtime container uses the Trips image, the public key and Redis. The browser sends the access JWT as the first text frame within five seconds. Missing, expired or invalid credentials close the connection with code 4401. An authenticated client receives `ready` after subscribing to its own Redis channel. Later `refresh` messages tell it to fetch authorized HTTP state. The socket never carries coordinates or a refresh credential.

Writes notify participants after the transaction commits. Driver position updates notify the assigned rider. Redis pub/sub notifications are transient. Browsers reconnect with backoff from 1 to 15 seconds and refresh periodically, about every 7 seconds with a live connection or 2.5 seconds while polling or sharing position. Relevant code lives in trips/live.py, trips/realtime.py and apps/rider-web/useLive.ts.

## Reproduction

- `make offers-check` creates two approved synthetic drivers and one rider. It exercises authentication, quote ownership, acceptance, decline, pre-pickup disconnection, timeout and late acceptance.
- `make dispatch-check` checks two bookings competing for one driver and validates the completed trip history.
- `make fleet` runs load/fleet.py with an isolated Redis container and a reproducible seed. Each round moves every driver approximately 30 metres and checks 40 queries against an exhaustive distance sort. Change the size with `make fleet args="--drivers 500 --rounds 3"`.
- `make rides-load` measures HTTP booking throughput independently. The fleet test excludes login, sockets, broker latency, reservation writes and driver response time.

The simulation invokes the same Redis index as dispatch. It does not create real accounts or send offers to the local rider app. The implementation keeps pricing in Trips and runs the socket gateway as a separate process. The [road snapshot](mobility.md) covers the five demo landmarks. Completed trips feed [mock settlement](payments.md).
