# RideMesh

A ride-hailing platform in the style of Uber, built to learn how production systems fail and how to fix them.

**Phase 9 · Weekly reservations, map selection and cashback** — Match a rider with a nearby approved driver, follow the vehicle on a map and complete the trip. Read the [rider guide](docs/rider-guide.md) or [download the PDF](docs/RideMesh-Rider-Guide.pdf). See the [daily progress log](docs/daily/).

Read the [Phase 9 walkthrough](docs/phase-nine.md) or [download the PDF](docs/RideMesh-Phase-9.pdf). Run `make phase-nine-check` after local deployment to verify recurring reservations.

Choose up to two intermediate stops, inspect your mock wallet and check driver bonuses. Read the [Phase 7 guide](docs/phase-seven.md), [PDF](docs/RideMesh-Phase-7.pdf) and [recovery notes](docs/design/recovery.md).

Run `make deploy-local` to build the full local app at [port 8080](http://127.0.0.1:8080/). Read the [Phase 6 guide](docs/mobility-guide.md), [PDF](docs/RideMesh-Mobility.pdf) and [technical notes](docs/design/mobility.md). Road snapshot © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL, via OSRM.

See the [pooling and demand guide](docs/pooling.md), [Phase 8 PDF](docs/RideMesh-Phase-8.pdf) and [staging instructions](deploy/README.md). After a driver accepts a solo ride, use [ride messages](docs/ride-chat.md) to coordinate pickup. Run `make chat-check` to test conversation isolation.

## Run the rider and driver demo

Use Docker Compose, uv and Node.js (tested with Node 22.19). From the repo root run

```bash
make rides-up
npm ci --prefix apps/rider-web
make rider
```

Open [RideMesh](http://127.0.0.1:5173/) and create a local demo account. Choose two Hyderabad landmarks and request a ride. Requests stay in Postgres after sign-out. The preview uses distance and local demand. A quote lasts 60 seconds. Matching runs locally. No money changes hands.

For a two-window demo, run `make demo-driver` in another terminal. Sign in with those printed credentials in a private window. Choose Charminar as the driver position and select **Go online**. In the rider window, book from Charminar. On the driver side choose **Accept ride** within 15 seconds, then **Head to pickup**, **Start trip**, then **Complete trip** and **Go offline**. See the [dispatch design](docs/design/dispatch.md) for limits and recovery behavior.

After completion, open the rider receipt, download it and try a full demo refund. Compare driver earnings before and after. See the [payments guide](docs/payments-guide.md), [payments PDF](docs/RideMesh-Payments.pdf) and [settlement design](docs/design/payments.md). Run `make payments-check` for the live replay and refund test or `make payments-load` for 10,000 isolated settlements.

Open **Schedule, promo & saved places** to save Home or Work, apply RIDE20 or choose a search time within 30 days. Use **Download all rides (CSV)** for the full rider history. See the [planning PDF](docs/RideMesh-Planning.pdf), [guide](docs/planning-guide.md) and [design](docs/design/planning.md).

After a completed ride, submit a private rating or open a support case. See the [rider and staff guide](docs/support-guide.md) or [support PDF](docs/RideMesh-Support.pdf). Run `make care-check` for an integration test, `make reconcile` for a read-only payment audit and `make reconcile-check` for isolated recovery tests.

The browser keeps credentials in memory and automatically refreshes expired access tokens. Sign-out revokes refresh access. Issued access tokens expire after 15 minutes. Reloading requires sign-in.

`make rides-up` generates signing keys and Django secrets in the ignored local .env file, runs migrations as each database owner and starts the APIs as application roles. Keep these development services on loopback. Stop Vite with Ctrl+C and the Compose stack with `make down`.

- [Identity API](contracts/openapi/identity.yaml) and [Trips API](contracts/openapi/trips.yaml) run behind Traefik on port 8080.
- [Rider API dashboard](http://localhost:3000/d/ridemesh-rides) shows request counts and mean latency after the telemetry export interval.
- `make rides-check` tests authentication, isolation, key conflicts, concurrent retries and [event schema](contracts/events/README.md) compliance. `make rides-burst` tests 100 requests for one booking with eight workers. Both leave synthetic accounts and trips in the local databases.
- `make lifecycle-check` verifies refresh, logout, driver applications, cancellation and ordered Redpanda delivery. `make rides-load` creates 3,000 distinct demo bookings. See the rider guide for a smaller test and staff access.
- `make dispatch-check` exercises a full trip, duplicate delivery and driver isolation. `make broker-recovery` **stops and restarts the project broker** to verify retry and recovery. Run this separately from other demos.
- `make offers-check` verifies live notifications, offer expiration, declines and driver replacement. `make fleet` checks 1,000 moving drivers in a temporary Redis container. See the [design notes](docs/design/offers.md).
- [Local platform](platform/README.md) covers the Phase 0 tracing demos and broker dashboard.

## Goal

- 7 Python microservices (Django, FastAPI, Flask), with a separate Postgres database for each service that needs durable storage
- Kafka-compatible events (Redpanda), Redis with an H3 geo index
- React + TypeScript rider and driver web apps with live maps
- OpenTelemetry metrics, logs and traces for every service; Kubernetes deployment
- A traffic simulator that drives thousands of fake drivers and riders, so that real failures show up
- Each failure reproduced under load, fixed, measured before and after, and written up in [docs/incidents/](docs/incidents/)

## Layout

| Path | Contents |
| --- | --- |
| `services/` | Backend services: identity, trips, realtime, location, dispatch, pricing, payments |
| `apps/` | Rider and driver web apps |
| `packages/` | Shared frontend packages (API client, realtime client, map) |
| `platform/` | Local infrastructure: Docker Compose, Postgres init, Traefik, OpenTelemetry, Grafana dashboards |
| `contracts/openapi/` | OpenAPI spec for each REST API |
| `contracts/events/` | JSON Schemas for Kafka events |
| `docs/adr/` | Architecture decision records |
| `docs/design/` | Design note per service |
| `docs/incidents/` | Reports for reproduced failures |
| `docs/templates/` | Templates for the documents above |
| `docs/daily/` | Daily progress log |
| `load/` | Load tests and the world simulator |
| `chaos/` | Failure-injection scripts |
| `deploy/` | Kubernetes manifests |
