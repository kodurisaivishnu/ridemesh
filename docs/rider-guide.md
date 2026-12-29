# RideMesh rider and driver guide

**Phase 9 · Days 7–18 · 27 December 2026**

Create a local account, find an available driver and follow the trip on a live map. Use two browser windows for the walkthrough on page two.

## Start the local demo

Use Docker Compose, uv and Node.js. The tested Node version was 22.19. Run these commands from the repository root. The first start builds the service images and applies PostgreSQL migrations.

```bash
make rides-up
npm ci --prefix apps/rider-web
make rider
```

Open [RideMesh at 127.0.0.1:5173](http://127.0.0.1:5173/). Leave the terminal running. If the page is already open, you can use the running services.

## Book and cancel a ride

1. Choose **Create account** with a demo username and a password of at least eight characters. Returning users can choose **Sign in**.
2. Select two different Hyderabad landmarks. Try Charminar to HITEC City. Review the price, driving distance and demand multiplier before booking.
3. Choose **Request ride**. Check that the trip appears once under **Recent rides** with the status **REQUESTED**.
4. Choose **Cancel ride** on the trip. Its status changes to **CANCELLED**. Sign out and sign back in to confirm the change persists.

The history shows your latest 50 requests. The demo offers five Hyderabad landmarks. Completed rides use simulated payments. A rider may cancel until the driver starts the trip.

## Apply to drive

Expand **Drive with RideMesh**. Choose a class. Enter a model, plate, DEMO-DL-1234 and DEMO-RC-1234. Submit once and look for **PENDING**. A staff member can approve or reject the application. Select **Check status** to see the decision. Approval unlocks the driver controls. Use fictional details.

## Stop or restart

Stop the web server with Ctrl+C. Run `make down` to stop the entire local Compose stack, including the Phase 0 demos. Named volumes retain the data. To restart, run `make rides-up` and `make rider`. Repeat npm installation when the lockfile changes.

---

# Complete your first matched ride

**Use separate accounts.** Keep the rider signed in. In another terminal run `make demo-driver`. This creates a new, approved synthetic driver and prints a random password. Keep the credentials private. The account persists locally. You can also use an account approved through Identity admin.

1. **Driver window** — Open [RideMesh](http://127.0.0.1:5173/) in a private window. Choose **Sign in**. Set **Share position** to Charminar and select **Go online**. This makes you eligible for offers.
2. **Rider window** — Select Charminar as pickup and HITEC City as destination. Wait for an available driver count, then choose **Request ride**.
3. **Driver window** — Choose **Accept ride** within 15 seconds. Select **Head to pickup**, then **Start trip**. Change the simulated landmark to move the blue marker. Watch the rider’s map update.
4. Choose **Complete trip** and then **Go offline**. The rider sees the completed trip in history.

![Rider view during a trip with browser-emulated GPS](images/live-trip.png)

---

# Driver offers and reassignment

A new offer shows the route, fare and remaining time. **Accept ride** reserves the trip for you. **Decline** sends it back to dispatch. Each driver receives at most one offer per trip.

![Driver view showing the countdown, fare, and decision buttons](images/driver-offer.png)

## Try a handoff

Create a second driver with `make demo-driver`. Use a separate browser session, set both drivers to the same pickup and go online. Request a new ride. Decline the first offer or let its 15-second timer run out. The other eligible driver should receive the next offer. A late acceptance is rejected.

If an accepted driver goes offline before pickup, the app starts a new five-minute search. The booking keeps its fare. If no other driver is available, the rider can cancel. Once the ride starts, assignment stays with the current driver.

---

# Live positions and trip controls

## Choose how to share location

The default position is a simulated landmark. To send device coordinates, go offline, select **Use device GPS**, choose **Go online** and grant browser permission. Use simulation if you are outside the pickup area. A device near another city cannot match a Hyderabad pickup.

Only the assigned rider receives the active driver position through trip history. Other riders see a nearby count. The Live indicator confirms a WebSocket subscription. Polling covers missed messages. Position updates expire after 20 seconds without a fresh sample. Select **Go offline** to stop sharing. Closing a tab lets the last update expire.

The map uses local landmarks by default. The optional **Street tiles** checkbox sends map-area requests to OpenStreetMap. Solid lines show OSRM routes. Dashed lines show a straight-line fallback.

## Matching rules

A worker searches H3 cells around the pickup and ranks eligible drivers within 1.5 km by straight-line distance. Drivers cannot match themselves or hold two active trips. A search lasts five minutes. If no driver matches, cancel the old request before trying again.

| Driver action | API and expected result |
| --- | --- |
| Check assignment | GET /trips/availability returns a trip or null |
| Go online or offline | POST /trips/availability accepts online, timestamp in milliseconds and a position when online |
| Check nearby supply | POST /trips/nearby accepts lat and lon and returns a count |
| Head to pickup | POST /trips/{id}/arrive → DRIVER_ARRIVING |
| Start trip | POST /trips/{id}/start → IN_PROGRESS |
| Complete trip | POST /trips/{id}/complete → COMPLETED |

## If tracking stops

Check permission, browser focus and device time. A stale sample or duplicate timestamp cannot refresh the position. Go offline and reconnect. Before pickup, dispatch looks for another driver after a position expires. After the trip starts, the same driver must reconnect.

---

# How the services work

The React app sends same-origin requests through the Vite development proxy to Traefik on port 8080. Traefik routes each request to its owning Django service. Each service connects to its own PostgreSQL database.

## API reference

| Method and path | Result |
| --- | --- |
| POST /identity/register | Creates a rider. An existing username returns 409. |
| POST /identity/login | Returns an access token and a refresh credential. |
| POST /identity/refresh | Rotates the refresh credential once. Reuse returns 401. |
| POST /identity/logout | Invalidates the supplied refresh credential. Returns 204. |
| GET or POST /identity/driver | Reads status or submits one application per account. |
| POST /trips | Accepts a route and an Idempotency-Key. Returns 202. |
| GET /trips | Lists the authenticated rider’s recent trips. |
| POST /trips/{trip_id}/cancel | Cancels a requested trip. A different rider gets 404. |

The repository includes both request and response schemas in `contracts/openapi/`. The event catalog and JSON Schema live in `contracts/events/`.

## Sessions and access

Access JWTs last 15 minutes. The browser holds both credentials in memory. On a 401 it tries one renewal and replays the original request with the same booking key. Reloading clears browser memory. Identity stores a digest of each refresh credential and keeps the original seven-day expiry across rotations.

**Logout revokes refresh access.** An already issued access token can still work until its expiry. A failed refresh requires a new login. Keep the development stack on loopback.

## Booking and event delivery

1. Trips uses the rider ID and request key to identify retries. The same key and route return the existing trip. A changed route with that key returns 409.
2. One database transaction saves the trip, its history entry and the outgoing event. Cancellation locks the trip and records the second transition once.
3. The relay sends the oldest pending event for each trip to `trips.v1`, keyed by trip UUID. It marks delivery after acknowledgment. A crash between acknowledgment and commit can cause duplicates. Consumers must deduplicate by event ID.

---

# Operations and verification

## Staff access

Run `make identity-admin` and `make trips-admin` in a second terminal to set up separate local staff credentials interactively. No default staff password is supplied.

- In [Identity admin](http://localhost:8080/identity/admin/), open **Driver applications**, review both references, mark both checks and approve or reject.
- In [Trips admin](http://localhost:8080/trips/admin/), inspect trips, trip events and outbox entries. Trip records are read-only. A blank sent timestamp means delivery is pending.

## Repeatable checks

Run these from the repository root after startup. They create synthetic accounts and persist test bookings. The full load test creates 3,000 bookings.

| Command | What it checks |
| --- | --- |
| `make rides-check` | Authentication, conflicting keys, eight retries and rider isolation |
| `make lifecycle-check` | Refresh reuse, logout, application, cancellation and broker order |
| `make rides-burst` | 100 attempts to create a single trip |
| `make rides-load` | 100 distinct booking requests per second for 30 seconds |
| `make rides-load args="--rate 5 --seconds 5"` | A smaller run with 25 bookings |

## Day 8 booking benchmark

**3,000 distinct bookings in 30.00 seconds** at 100.0 requests per second. Median latency was 71.5 ms and p95 was 91.4 ms. All 3,000 associated outbox entries had a broker acknowledgment. The test used one authenticated synthetic rider and 16 client workers. It measures a short local run with fixed fares. It excludes matching and payment.

Keep drivers offline during synthetic load tests. Fresh test requests participate in the same five-minute matching queue as demo rides.

## Troubleshooting

Run `make ps` if a service fails to respond. For delayed events, inspect `make logs s=trip-relay` and the [Redpanda dashboard](http://localhost:3000/d/ridemesh-redpanda). For API errors, use the [Rider API dashboard](http://localhost:3000/d/ridemesh-rides) and filter by endpoint. If the browser session expires, sign in and check history before submitting a new request.


---

# Recovery and diagnostics

## What survives an interruption

Trip history, pending events, assignments and processed request IDs live in PostgreSQL. Live coordinates expire in Redis. The dispatch worker runs separately using the Trips image and database. It consumes the trips.v1 topic with the dispatch-v1 group.

The worker records the event ID and queues the request in the same transaction. It commits the Kafka offset afterward. A replay can repeat delivery while the stored ID prevents repeated processing. A trip row lock and a database uniqueness constraint guard assignment. A malformed envelope leaves its partition, offset and reason in **Rejected records** under Trips admin.

## Verify the local installation

Run the following separately with the application running. The checks create synthetic accounts and records. The recovery check briefly stops the local broker, so schedule it outside other demonstrations.

```bash
make dispatch-check
make broker-recovery
make rpk args="group describe dispatch-v1"
make broker-check
```

The dispatch check competes two bookings for one driver, retries transitions and validates the event history. The recovery check books while the broker is stopped, waits for pending delivery, restarts the broker and replays the event twice. If the terminal is forcibly closed while the broker is stopped, run `make up` to restore it.

## Day 9 verification

| Check | Observed result |
| --- | --- |
| Two browser sessions | GPS emulation, match, movement, start and completion passed |
| Competing trips | One active assignment, one waiting request |
| Broker outage | Booking persisted, publication resumed and one receipt remained after replay |
| Consumer | Stable group and zero lag after catch-up |
| Code checks | 24 automated tests passed. Both OpenAPI contracts validated. |

For delays inspect `make logs s=dispatch` and `make logs s=trip-relay`. A zero group lag means the worker caught up. It does not guarantee an eligible driver is online.


---

# Pricing, live updates and fleet testing

## Read a quote

The demo starts at ₹40 and adds ₹12 for each road kilometre between demo landmarks. Each waiting request above nearby supply adds 10% of the base fare, up to 50%. For a 5 km trip the base fare is ₹100. Two excess requests bring it to ₹120. Only completed rides generate a mock charge.

The app refreshes the preview every 45 seconds. A signed quote lasts 60 seconds and belongs to one rider and route. A successful booking locks its price. An expired quote prompts a new review.

## Live API additions

| Interface | Purpose |
| --- | --- |
| POST /trips/quote | Return a signed amount, distance, multiplier and validity |
| POST /trips/{id}/accept | Accept a current offer before expiry |
| POST /trips/{id}/decline | Release the offer and skip this driver for this request |
| WebSocket /live | Authenticate with an access token and receive refresh messages |

If the connection drops, the browser shows **Polling** and reconnects automatically. A live socket signals changes. Authenticated HTTP requests retrieve the actual ride and position details. The design notes in docs/design/offers.md explain delivery and recovery.

## Day 10 measurements

`make offers-check` verified driver decline, timeout, late acceptance rejection, pre-pickup replacement, quote ownership and socket authentication. The browser check used two sessions with emulated GPS and completed the trip.

`make fleet` created an isolated Redis container and moved 1,000 simulated drivers. It compared nearby-driver lists and ordering against exhaustive distance searches.

| Measurement | Local result |
| --- | --- |
| Position updates and H3 cell changes | 5,000 updates, 220 cell changes |
| Correct ranked candidate lists | 200 of 200 |
| Median and p95 lookup time | 3.40 ms and 5.31 ms |
| Automated tests | 26 passed |

These timings cover the location index. They exclude the network journey through the app, Kafka delivery and the driver's response time.

---

# RideMesh · Receipts and refunds

**Phase 3 · Local demo · 24 December 2026**

RideMesh settles completed trips with simulated money. No card or bank account is required. Sign in again if your session predates the Payments service.

1. Complete a trip in the driver window. In the rider window, open **Recent rides** and choose **Receipt** once the fare shows as paid.
2. Select **Download receipt** to save a text copy. Check the fare against the original quote and compare the driver share with **Earnings** in the driver window.

![Rider receipt showing the fare, driver share and platform fee](images/payment-receipt.png)

## Reverse the demo fare

Select **Refund demo fare**, then **Confirm refund**. The full fare is reversed once. The trip stays completed. The driver’s net earnings decrease by the original driver share. Download a fresh copy to keep the updated status.

---

# How settlement works

## Follow a fare

For a direct ₹165.72 trip the platform keeps ₹33.14 and the driver earns ₹132.58. RideMesh rounds the 20% fee to the nearest paisa and assigns the remainder to the driver. The ledger stores integer paise. Each row sums to zero.

| Operation | Rider | Driver | Platform |
| --- | ---: | ---: | ---: |
| Capture | −16,572 | +13,258 | +3,314 |
| Refund | +16,572 | −13,258 | −3,314 |

## Check a delayed payment

The worker reads completed rides from `trips.v1`. It retries after two and four seconds. If three attempts fail, open the receipt and select **Retry payment**. The same payment ID protects against duplicate charges if the gateway already succeeded. The trip view catches up when the next outcome arrives on `payments.v1`.

## API access

Use an Identity bearer token. Replace `{trip}` with the trip UUID. The server obtains the amount from the completed trip.

| Request | Result |
| --- | --- |
| GET /payments | Latest 100 records across both roles and lifetime driver totals |
| GET /payments/{trip} | Receipt for the rider or assigned driver |
| POST /payments/{trip}/retry | Rider requeues a failed fare |
| POST /payments/{trip}/refund | Rider reverses a captured fare in full |

## Reproduce the checks

Run `make rides-up` from the repository root. Run `make payments-check` to complete a local ride, replay completion twice and submit eight concurrent refunds. The verified result was one capture, one reversal and zero net earnings for the test driver.

Run `make payments-load` for the isolated PostgreSQL test. All 10,000 fares settled despite 500 initial declines, 500 simulated lost responses and 1,000 replays. After 500 refunds the journal still balanced. The 19.82-second run excludes HTTP and broker delivery.

---

# RideMesh · Ratings and support

**Phase 4 · Rider and staff guide · 24 December 2026**

## After a ride

Open **Recent rides** and find a completed trip. Choose **Rate this ride**, select one to five stars and optionally add a comment of up to 500 characters. Check it before submitting. The rating is final and visible to you and authorized staff.

Use **Get help with this ride** for a fare dispute, a lost item or feedback on the ride. Describe the issue in up to 1,000 characters. Leave out sensitive details. You can open one case per completed ride.

![A five-star review and a resolved fare dispute](images/support-reply.png)

## Find the response

The app shows a dismissible banner when ride status changes or support replies during your session. Open **Support · Resolved** for the full response. After signing back in, you can still read the reply in the latest 50 rides. The demo sends no email, SMS or device notifications.

## Resolve a case as staff

Run `make trips-admin` once if you need a local administrator. In Trips admin at **http://localhost:8080/trips/admin/**, open **Support cases**. Filter by topic or resolution and search by trip or rider ID. The dashboard counts all open and resolved cases. Staff with review access also see the average rating across all reviewed rides.

Open a case, enter a reply and save. A nonempty reply closes the case. A reply does not move money. The rider can reverse a captured mock fare separately from the receipt.

---

# Payment reconciliation

## Check the local records

Start the stack with `make rides-up`. Run `make reconcile` from the repository root. The audit compares mock gateway receipts with payment status and the rider, driver and platform entries. It prints payment IDs for any discrepancies and exits with a nonzero status if any remain.

A payment awaiting its first charge or a declined payment with no gateway receipt and no journal entry is consistent. If a worker is actively processing a payment, give it time to finish and run the audit again.

| Finding | What to do |
| --- | --- |
| CAPTURE | The gateway recorded the correct fare. The local capture is missing. Check the ID and recover it. |
| REFUND | The original capture matches and the gateway recorded a full reversal. Recover the missing refund. |
| INVESTIGATE | Amounts, status or journal entries disagree. Inspect the records before taking action. |
| ORPHAN | A gateway receipt has no matching payment. Trace the original trip and payment ID. |

## Recover one confirmed operation

Use the payment UUID from the report. Replace the placeholder before running the command.

```bash
make reconcile RECOVER=payment-uuid
```

Recovery locks the payment and rechecks the evidence. For a confirmed gap it posts the missing journal entry and queues the outcome in one transaction. It never calls the gateway. Repeating recovery on a consistent payment leaves it unchanged. Investigations and orphan receipts require separate review.

## Verify the workflow

- `make reconcile-check` uses temporary PostgreSQL tables. It rolls back a capture and a refund after recording the gateway result, recovers each twice and checks for duplicate entries. It also tests conflicting amounts and missing payments.
- `make care-check` creates synthetic accounts, a ride, a review and an open case on the local stack. It checks access, validation, repeated submissions and history. The test records persist.

---

# RideMesh · Plan a ride

**Phase 5 · Rider guide · 24 December 2026**

Choose a pickup and destination. Open **Schedule, promo & saved places**. Leave the time blank to ride now, or choose a time in the next 30 days. The browser uses your local time.

![Booking options with the RIDE20 code and a saved Work landmark](images/planning.png)

## Save time and check the price

- Set **Saved Home** or **Saved Work** to one of five landmarks. Select **From here** or **To here** to use it. Choose **No saved place** to remove it.
- Enter **RIDE20** for 20% off, capped at ₹50. A ₹100 fare becomes ₹80. A ₹300 fare becomes ₹250. Check the displayed saving before you book. The code is reusable in this demo.
- Select **Schedule ride**. The fare locks now. Driver search starts at the chosen time and lasts up to five minutes. A driver is not reserved in advance. To change the time, cancel in **Recent rides** and book again.

---

# History and driver performance

## Export your rides

Under **Recent rides**, choose **Download all rides (CSV)**. The screen shows up to 50 recent requests. The file includes your complete rider history, newest first, including scheduled and cancelled requests.

The file contains trip IDs, booking and scheduled times in UTC, pickup and destination coordinates, status, promo, currency, fare in paise and payment status. Divide the fare by 100 for rupees. A cancelled ride can have a quoted fare without a charge. Keep this file private because it includes location history.

## Read the driver figures

Approved drivers see lifetime performance above their ride history. A scheduled trip counts once it is completed. Gross fares include the full discounted fare before fees or refunds. Use **Earnings** to see the actual simulated driver share after reversals.

| Example | Amount |
| --- | ---: |
| Original quote | ₹100 |
| Fare after RIDE20 | ₹80 |
| Driver share before a refund | ₹64 |
| Platform fee | ₹16 |
| Driver net after a full refund | ₹0 |

## Check dispatch and recovery

From the repository root, run `make rides-up` and then `make ride-health`. Any schedule, unpublished trip event or expired offer delayed by more than 60 seconds triggers a nonzero exit. Inspect `make logs s=dispatch` for matching and `make logs s=trip-relay` for event delivery.

After a delay, dispatch uses only the remaining portion of the original five minutes. If time runs out, the app shows **Search ended**. Cancel and request again.

- `make planning-check` creates local test accounts and verifies booking, cancellation, replay, fare, driver figures and private CSV export.
- `make schedule-recovery-check` simulates a delay and rolls back its test records. It checks the monitor and confirms that dispatch respects the original search window.

---

# RideMesh · Routes and sharing

**Phase 6 · Rider guide · 24 December 2026**

Choose two landmarks and select **Standard** or **XL**. XL costs 1.4 times the Standard tariff at the same demand level. Promotions apply afterward. Each class has its own available drivers and demand multiplier.

The map shows estimated driving time. Once the trip starts, the arrival clock adds this duration to the recorded start time. Traffic and changes of route do not update the estimate.

![Shared trip with route and driver position](images/shared-trip.png)

## Share an active trip

In **Recent rides**, open **Share this trip** after a driver accepts. Choose **Create private link** and copy it into a separate browser window on this computer. Anyone with the link can see both stops and the driver's position. **Stop sharing** revokes access. Links also end after 30 minutes, replacement, reassignment, cancellation or completion.

**Emergency assistance** opens the phone dialer for [India's 112 service](https://www.mha.gov.in/sites/default/files/AREnglish_24032026.pdf#page=301) on supported devices. Use it only for a real emergency. RideMesh sends no alert or location to responders.

---

# Driver review and staff reports

## Apply with demo references

Open **Drive with RideMesh** and choose a vehicle class. Enter synthetic details only. Each demo document reference needs the prefix shown and four to twelve uppercase letters or digits after it.

| Field | Example |
| --- | --- |
| Vehicle class | XL |
| Vehicle model | Demo van |
| Registration plate | DEMO 123 |
| Demo licence reference | DEMO-DL-1234 |
| Demo registration reference | DEMO-RC-1234 |

Submit once. The application stays pending until staff review it. Use **Check status** to refresh. The demo checks the reference formats and records a staff decision. It does not authenticate real documents or consult government registries.

## Review an application

1. Run `make identity-admin` if you need a local staff account.
2. Open [Identity admin](http://127.0.0.1:8080/identity/admin/) and select **Driver applications**. Find the record by username or plate.
3. Review the two demo references and vehicle category. Mark both checks before approving. Staff can also reject an application.
4. For a quick test, `make demo-driver CATEGORY=XL` creates a preapproved synthetic XL driver. The default class is Standard.

## Read the dashboard

Run `make trips-admin` to create separate credentials if needed. Open [Trips admin](http://127.0.0.1:8080/trips/admin/trips/trip/). Filter by class, booking date, ride status or payment status. The summary follows the current filters.

Completion is completed rides divided by all requests in the selection. Gross fares count completed trips before refunds and platform fees. Compare the refund count with the payment audit before interpreting gross fares as revenue.

---

# Local deployment and load tests

## Run the built app

With Docker Compose, uv and Node.js installed, run the following from the repository root.

```bash
make deploy-local
```

Open [RideMesh on port 8080](http://127.0.0.1:8080/). This command runs tests, installs locked browser dependencies, builds the app and backend images, migrates databases and starts the local stack. It checks the dispatch queues and the web entry point. A custom TRAEFIK_PORT changes the address printed by the command.

Use `make ps` for container health. Use `make down` to stop the project while retaining named volumes. This deployment stays on loopback. Shared links work only on the same machine.

## Reproduce the checks

| Command | Scope |
| --- | --- |
| make admin-check | Approval gate and filtered reports in rolled-back transactions |
| make mobility-check | Category selection, quotes and link lifecycle with test accounts |
| make quote-load | One synthetic rider, 80 requests at each concurrency level |
| make reconcile | Compare mock gateway records and ledger entries |

## Measured quote performance

| Concurrent clients | Quotes per second | p95 latency |
| --- | ---: | ---: |
| 1 | 51.3 | 32.5 ms |
| 4 | 148.2 | 42.8 ms |
| 12 | 167.3 | 96.8 ms |

All 240 requests succeeded in this short local run. It measured cached road quotes through the gateway. It excludes dispatch, settlement and live routing.

Route data comes from [OSRM](https://project-osrm.org/) and [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. The snapshot covers all 20 directed routes among the five landmarks. Other points use straight-line distance without an arrival estimate.

---

# RideMesh · Stops and wallet

**Phase 7 · Rider and driver guide · 27 December 2026**

## Plan a multi-stop ride

1. Choose a pickup, select **+ Add stop** once or twice, and pick a final destination. Use a different landmark for every point.
2. Review the order, estimated driving time and fare. The quote includes all legs. It excludes waiting time at stops. Remove a stop before booking to change the route.
3. After pickup, the driver chooses **Start trip** and confirms each stop in order. The rider sees progress in **Recent rides**. The driver can complete the ride after the last stop.

## Follow the money

Open **Demo wallet** below the map. Select **Add ₹500 demo credit**. A completed fare reduces the balance. A full refund restores it. The balance includes all historical fare entries. The list shows the latest 100 movements.

![A demo credit followed by a ride fare](images/wallet.png)

The example shows ₹500 of credit and a ₹703.94 fare, leaving a ₹203.94 deficit. The demo permits negative balances and never collects real money.

---

# Bonuses and review flags

## Calculate the driver's share

Each confirmed intermediate stop transfers ₹10 of the platform fee to the driver, up to the full fee. The base fee is 20% of the discounted fare rounded to the nearest paisa. The rider pays the quoted amount.

| Ride | Driver share | Included bonus | Platform |
| --- | ---: | ---: | ---: |
| ₹200 direct | ₹160 | ₹0 | ₹40 |
| ₹200 with one stop | ₹170 | ₹10 | ₹30 |
| ₹200 with two stops | ₹180 | ₹20 | ₹20 |
| ₹60 with two stops | ₹60 | ₹12 | ₹0 |

The receipt shows the original split. **Driver earnings** includes the bonus once. A full refund reverses the entire credit to the driver, including the bonus. A stop confirmation records what the driver reported. The demo does not verify physical arrival.

## Review unusual bookings

Open **Trips** in [Trips admin](http://127.0.0.1:8080/trips/admin/trips/trip/). Filter by **Risk reason** and choose unreviewed records. The first matching rule is recorded at booking.

- A discounted fare of ₹1,000 or more.
- At least five requests by the same rider in two minutes, including the current request.
- At least three already refunded rides booked by that rider in the past 24 hours.

These signals can flag legitimate activity. Check the trip and payment records before drawing conclusions. Staff with trip change permission can select **Mark selected risk flags reviewed**. The action records an admin log entry. No automatic penalty, refund or booking block follows.

## Reproduce the checks

Run `make phase-seven-check` on the local stack. It tests six concurrent credit requests using one key, an altered quote, a flagged booking, stop order, wallet privacy and a refund. It leaves synthetic records. Run `make admin-check` to test review permissions with temporary staff accounts.

---

# Backups and release checks

## Protect local data

Run `make backup` to write separate Identity, Trips and Payments PostgreSQL dumps and checksums to a private folder under `.backups/`. These archives contain sensitive account and location data. They are excluded from Git and are unencrypted. Keep access restricted.

Run `make backup-loop` in a dedicated terminal for an immediate snapshot and another every 24 hours while the process runs. Stop with Ctrl+C. No schedule is installed. The loop exits on failure. Monitor storage and manage retention separately.

## Rehearse recovery

Run `make restore-check` to take a fresh snapshot and restore it into a temporary, network-isolated PostgreSQL container. To test an existing snapshot, use its directory from the backup output.

```bash
make restore-check ARCHIVE=.backups/your-snapshot-directory
```

The drill checks the archive hashes, restores the schema and tables, queries each database with its application role and checks journal balance. It discards the temporary container on exit. The active databases stay untouched.

The dumps are independent snapshots. They exclude Kafka, Redis, signing keys, environment files and externally stored assets. A full recovery requires the matching application version, separate secret recovery and reconciliation of trip completions with settlement.

## Check a release

| Command | Purpose |
| --- | --- |
| make deploy-local | Build and start the loopback demo |
| make release-check | Check dependencies, tests, migrations, dispatch, settlement and restore |
| make production-check | Report Django deployment warnings on the running services |
| make https-config-check | Check strict HTTPS settings in separate processes using a placeholder hostname |

The local gateway uses HTTP. The running services fail the strict production check by design. A separate settings check cannot establish that a real domain, certificate or proxy works.

---

# RideMesh · Ride messages

**Phase 8 · First feature · 27 December 2026**

Once a driver accepts a solo ride, the rider and driver can exchange short messages from the trip screen. For example, let the driver know which entrance to use. Avoid sensitive details. Drivers should use the panel only when safely parked.

![Two-way pickup conversation](images/ride-chat.png)

## Try it locally

1. Run `make deploy-local` and open [RideMesh](http://127.0.0.1:8080/) in separate rider and driver browser sessions.
2. Request and accept a ride. Send a message of up to 500 characters. Check the other window and send a reply.
3. Cancel or complete the trip. The panel closes. A new driver gets a fresh conversation if the assignment changes. A shared-trip link never grants chat access.

## How it works

The app displays the latest 50 messages. WebSocket notifications prompt a refresh, with a six-second polling fallback. A retry with the same message key returns the original result. An old draft cannot be sent to a replacement driver.

Trips deletes message rows on reassignment, cancellation and completion. Database backups made during a trip can still contain the conversation. The local HTTP demo has no end-to-end encryption.

Run `make chat-check` for the local two-driver test. It creates synthetic accounts and a cancelled ride, checks access and duplicate requests, and verifies message cleanup.

---

# RideMesh · Pool a ride

**Phase 8 · Rider and driver guide · 27 December 2026**

## Try a shared journey

1. Open [RideMesh](http://127.0.0.1:8080/) in three isolated browser sessions. Use two different rider accounts and one approved Standard driver.
2. Both riders choose **Charminar** to **HITEC City** and check **Pool with one rider**. Use an immediate Standard ride with no intermediate stops or promo code.
3. Check the fare per seat and request both rides. The accounts must choose the same pickup and destination in the same order. One rider cannot claim both seats.
4. The driver goes online near Charminar and accepts one offer for two riders. The offer shows the combined fare. Both riders see the driver on their maps.
5. Complete the ride. Each rider gets a separate receipt and wallet charge. A full refund reverses only that seat. Driver performance counts bookings, so one shared journey counts as two completed bookings.

## What each person pays

Each seat costs half the base Standard fare, rounded up to a whole paisa. Demand pricing does not apply. A ₹200 base fare costs each rider ₹100. An odd number of paise can add one paisa to the combined total.

The first booking starts a five-minute search window. The app waits for another eligible rider before requesting a driver. If the search expires, cancel and book again. There is no automatic switch to a full-price solo ride.

## Cancellation and privacy

Before the trip starts, either rider can cancel the pair. Both bookings close without charges. Once the driver starts the ride neither rider can cancel. Driver replacement keeps the seats together. The two riders have distinct trip IDs and cannot read each other's receipts. In-app messaging is available on solo rides only.

---

# Pickup demand and forecasting

Sign in as an approved driver. Open **Pickup demand & forecast** and select the last or next 30 minutes. The map refreshes once a minute while open. Larger circles indicate more requests. The table gives exact counts and forecast values for all five landmarks.

![Driver demand map and thirty-minute forecast](images/demand.png)

## Read the estimate

The estimate combines recent activity with the same half-hour on up to seven previous days. With little history the recent windows have more influence. A forecast of 0.8 means an estimated average of 0.8 requests. It is not a probability of finding a rider.

Counts include cancellations, each pooled seat and simulated test bookings. Scheduled rides count at booking time. The report excludes off-landmark coordinates. It does not change fares, assign drivers or guarantee demand.

---

# RideMesh · Weekly reservations

**Phase 9 · 27 December 2026**

## Choose a route on the map

1. Sign in at [RideMesh](http://127.0.0.1:8080/). In the pickup preview, select **Set pickup on map**. Choose the dot for Hussain Sagar.
2. Select **Set destination on map** and choose Gachibowli. Check the route, fare and distance. The dropdowns offer the same five landmarks and work with a keyboard.
3. Open **Schedule, promo & saved places**. Choose a local start time two days from now. Set **Weekly rides** to three and review the total before booking.

The scheduled time starts a driver search. Availability depends on who is online then. Book up to four rides at seven-day intervals. Every start must be within the next 30 days. RideMesh stores UTC timestamps, so the local hour can shift across a daylight saving change. Pooling requires an immediate ride.

## Manage upcoming rides

Open **Upcoming reservations** below the map. Each entry shows its date, route, fare and week number. Choose **Cancel this ride** to skip one week. **Cancel remaining series** asks for confirmation and removes every still-scheduled start in that series. Rides already searching or underway keep their current status. Check recent rides for individual cancellation options.

## Check your rewards

Open **Demo wallet**. Each captured fare earns ₹5 in mock cashback, including each paid pool seat. A refund removes that reward. Historical captures and refunds count too. With ₹500 in demo credit, a ₹120 fare leaves ₹385 after cashback. A full refund brings the balance back to ₹500.

---

# RideMesh · Operations

**Dispatch, payments and verification**

## How offers are ranked

Eligible drivers must meet the existing category, location freshness and 1.5 km radius checks. Each completed journey matched in the last hour adds 75 metres to the driver's ranking distance, capped at 300 metres. A pooled journey counts once. The physical radius stays fixed.

For example, a driver 100 metres away with two recent journeys ranks behind a driver 180 metres away with none. The offer still checks availability, previous exclusions and rider identity. This rule uses distance and workload without estimating traffic.

## Read the trip dashboard

Open Trips admin and select Trips. The current filters apply to scheduled bookings, active searches, pending offers, timed-out requests and mean time to match. The mean uses rows with a match timestamp and starts at the scheduled time or booking time. Counts represent bookings, including both seats of a pool.

## Verify the release

| Local check | What it exercises |
| --- | --- |
| make deploy-local | Unit tests, app build, migrations and health |
| make phase-nine-check | Weekly dates, pricing, retries and ownership |
| make phase-seven-check | Cashback, refund, wallet isolation and driver bonus |
| make admin-check | Filtered analytics and staff permissions |
| make reconcile | Fare journal discrepancies |

The integration checks create synthetic accounts and trip history. Use the local demo stack. The separate AWS preview template requires a prepared image and private network. See deploy/README.md for setup, verification and cleanup. No AWS launch was performed.
