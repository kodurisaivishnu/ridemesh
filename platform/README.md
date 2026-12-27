# Local platform

Postgres, Redis and Redpanda for local development, plus an optional observability stack (Grafana with Prometheus, Loki and Tempo), run with Docker Compose.

```bash
make up          # start Postgres, Redis, Redpanda; wait until healthy (creates .env on first run)
make obs-up      # also start observability; Grafana on http://localhost:3000
make broker-check # verify the Redpanda dashboard after make up and make obs-up
make otel-smoke  # send a test trace, metric and log line; fails if Grafana can't find them
make hello-up    # build and start Traefik and the hello services (and observability)
make trace-check # request through Traefik; fails unless Tempo shows one trace across both
make trace-check path=/django/hello  # same, for another route
make exit-check  # Phase 0 exit check: Traefik -> Django -> Flask -> FastAPI, one trace
make hello-down  # stop Traefik and the hello services
make ps          # status and health
make psql db=trips
make rpk args="topic list"
make stats       # memory per container
make obs-down    # stop observability only, keep its data
make down        # stop everything, keep data
make nuke        # stop everything and delete all data
```

| Service | Image | From the laptop | From other containers |
| --- | --- | --- | --- |
| Postgres | `postgres:18.6-alpine` | `127.0.0.1:5432` | `postgres:5432` |
| Redis | `redis:7.4.11-alpine` | `127.0.0.1:6379` | `redis:6379` |
| Redpanda (Kafka API) | `redpandadata/redpanda:v26.2.4` | `localhost:19092` | `redpanda:9092` |
| Schema Registry | built into Redpanda | `localhost:18081` | `redpanda:8081` |
| Grafana | `grafana/otel-lgtm:0.34.0` | `http://localhost:3000` | `lgtm:3000` |
| OTLP (gRPC / HTTP) | same container | `localhost:4317` / `localhost:4318` | `lgtm:4317` / `lgtm:4318` |
| Traefik (gateway) | `traefik:v3.7.13` | `http://localhost:8080` | `traefik:8080` |
| Traefik dashboard | same container | `http://localhost:8081` | |
| hello-fastapi | built from `services/hello-fastapi` | through Traefik only: `localhost:8080/fastapi/…` | `hello-fastapi:8000` |
| hello-flask | built from `services/hello-flask` | through Traefik only: `localhost:8080/flask/…` | `hello-flask:8000` |
| hello-django | built from `services/hello-django` | through Traefik only: `localhost:8080/django/…` | `hello-django:8000` (but see `ALLOWED_HOSTS` in its README) |

## Design decisions and why

### One Postgres server, one database per service

The plan's first rule is *database per service*: no service reads another service's tables. Locally, one Postgres server holds five databases (`identity`, `trips`, `dispatch`, `pricing`, `payments`) instead of five servers, which saves memory. Location and Realtime have no database; their data lives in Redis or nowhere.

The rule is enforced by Postgres itself, not by convention. `REVOKE ALL ON DATABASE ... FROM PUBLIC` removes the default right of every role to connect, so `trips_app` gets `permission denied for database "payments"`.

### Two roles per service: owner and app

| Role | Used by | Can |
| --- | --- | --- |
| `<service>_owner` | migrations (Django, Alembic) | create, alter and drop tables in its own database |
| `<service>_app` | the running service | read and write rows only (`SELECT, INSERT, UPDATE, DELETE`) |

This is least privilege. If the running service has a SQL-injection bug or a bad deploy, the worst it can do is change rows: it cannot `DROP TABLE` or `ALTER` the schema. `ALTER DEFAULT PRIVILEGES` makes every table the owner creates later usable by the app role automatically, so migrations never need a manual `GRANT`.

The init script passes names and passwords as psql variables (`:"name"` for identifiers, `:'pw'` for strings). psql then quotes them correctly, instead of pasting text into SQL, which is how SQL injection happens.

Verified on day 1: app roles connect only to their own database; app roles can insert and select, but `DROP TABLE` fails with "must be owner", and `CREATE TABLE` fails with "permission denied for schema public".

### Init scripts run once

Files in `docker-entrypoint-initdb.d` run only when the data volume is empty. Changing the script or the passwords in `.env` later has no effect until `make nuke` deletes the volume. For the same reason, the Makefile creates `.env` only when it is missing: overwriting it would leave passwords that no longer match the database.

### Healthchecks and `up --wait`

A running container is not a ready service. Each container has a healthcheck, and `make up` uses `docker compose up --wait`, which returns only when all three report healthy. The Postgres check connects over TCP (`-h 127.0.0.1`): during first-start init, Postgres accepts only socket connections, so the container stays unhealthy until the init script has finished.

### Redis: `noeviction` and no persistence

When Redis reaches `maxmemory` it either deletes keys (eviction) or rejects writes. Dispatch will store driver locks in Redis. If Redis silently evicted a lock, two trips could match one driver. With `noeviction`, a full Redis fails loudly instead. Persistence is off because positions and locks are short-lived; anything that must survive a restart lives in Postgres.

### Redpanda instead of Kafka

Redpanda speaks the Kafka protocol, so the same client libraries work, but it is a single binary without ZooKeeper or a JVM. It idles at about 120 MiB here, much less than a Kafka broker, and includes a Schema Registry.

**Two listeners (advertised listeners).** A Kafka client first asks any broker for the cluster's addresses, then connects to the address the broker *advertises*. Containers must be told `redpanda:9092`, because that name resolves on the Docker network. Programs on the laptop must be told `localhost:19092`, because `redpanda` means nothing there. One listener per audience, each advertising the address its clients can reach:

```
asked on localhost:19092  -> "I am localhost:19092"
asked on redpanda:9092    -> "I am redpanda:9092"
```

Getting this wrong is the classic Kafka-in-Docker bug: the first connection works, then the client is redirected to an address it cannot reach and hangs.

### Security and resource limits

- Every port is bound to `127.0.0.1`, so the databases are not reachable from other machines on the same Wi-Fi. A plain `"5432:5432"` would bind `0.0.0.0` (every network interface). A host firewall such as ufw would not help: Docker writes its own iptables rules for published ports, and that traffic never reaches ufw's rules.
- Every container has `mem_limit`. The laptop has 7.4 GB of RAM, and a runaway container should be killed rather than freeze the machine.
- Passwords are random, generated into `.env`, which git ignores. `.env.example` documents the variables without secrets.
- Image versions are pinned (`postgres:18.6-alpine`, not `postgres:latest`), so the stack is the same next month and on another machine.

### Native Docker Engine, not Docker Desktop

On Linux, Docker Desktop runs containers inside a virtual machine that reserves memory up front. The native engine runs them directly on the host kernel. The Makefile sets `DOCKER_CONTEXT=default` for this project only, which selects the native engine without changing the laptop's global Docker setting. Run raw `docker` commands the same way: `DOCKER_CONTEXT=default docker ps`.

### Postgres 18 data path

The Postgres 18 image stores data in `/var/lib/postgresql/18/docker`, not `/var/lib/postgresql/data` as earlier versions did. The volume is mounted at `/var/lib/postgresql`, which also leaves room for an in-place `pg_upgrade` to a later major version.

## Observability

Decision and alternatives: [ADR-0002](../docs/adr/0002-observability-stack.md).

### One container for all of it

`grafana/otel-lgtm` runs six programs in one container. A service only needs to know one address, the OTLP endpoint; the collector sends each signal where it belongs:

```
service --OTLP--> collector (4317 gRPC, 4318 HTTP)
                    |- traces  -> Tempo
                    |- metrics -> Prometheus
                    |- logs    -> Loki
                                   \- Grafana reads all three (port 3000)
```

Pyroscope (continuous profiling) also runs, because the image's startup script has no switch to turn it off. It uses about 40–70 MiB.

The image is made for development: no high availability, no retention tuning, and every part shares one memory limit. Phase 5 replaces it with the separate tools.

### Started only when needed

The service has the Compose profile `observability`, so `make up` does not start it. It is the biggest container in the stack, and most days only need it while a service is being traced. The Makefile passes the profile to `down`, `ps`, `logs`, `stats` and `nuke`, so those still cover it.

### Grafana plugins turned off to save memory

Grafana starts most data-source plugins as separate processes. Out of the box the container idled at **893 MiB**, about 180 MiB of it plugins this project never uses: MySQL, MSSQL, InfluxDB, OpenTSDB, Elasticsearch, Jaeger, Zipkin, Google Cloud Monitoring and an AI plugin. `GF_PLUGINS_DISABLE_PLUGINS` stops them. After that it idles at **300–580 MiB** in `docker stats`, of which ~330 MiB is process memory and the rest is file cache. The number moves with how much the laptop is swapping.

Grafana usage reports, update checks and plugin auto-updates are off, so nothing phones home and plugins don't change version on their own.

### Grafana has no login

The image lets anyone in as Admin without a password. That is acceptable only because the port is bound to `127.0.0.1`. Never publish port 3000 on `0.0.0.0`.

### The smoke test checks, not just sends

`make otel-smoke` ([otel_smoke.py](otel_smoke.py)) sends one span, one counter and one log line, then queries Tempo, Prometheus and Loki through Grafana until each one appears. It exits 1 if any is missing. A made-up trace id returns 404 and an unknown run id finds no logs, so the checks can fail. Three things it shows that every service will need:

- **Flush before exit.** The SDK batches telemetry. Without `shutdown()`, a short script exits before anything is sent.
- **Logs carry the trace id.** The log line is written inside the span, so Loki stores its `trace_id` and Grafana can jump from a log line to its trace.
- **No ids in metric labels.** Each distinct label value creates a new time series. A run id or trip id as a label would grow Prometheus without limit. Ids go on spans and logs.

Names change on the way in. The counter `smoke_runs` becomes `smoke_runs_total` in Prometheus (counters get `_total`), `service.name` becomes the label `job`, and in Loki it becomes `service_name`.

## Gateway (Traefik)

Decision and alternatives: [ADR-0004](../docs/adr/0004-service-skeleton-and-gateway.md).

### One way in

Traefik is the only container the services can be reached through. The services publish no ports: `curl localhost:8000` from the laptop is refused. Traefik listens on `127.0.0.1:8080`, picks a route by path, and forwards the request on the Compose network.

```
curl localhost:8080/fastapi/hello
  -> Traefik, entrypoint "web" (:8080)
     -> router hello-fastapi       rule PathPrefix(`/fastapi/`)
     -> middleware strip-fastapi   /fastapi/hello becomes /hello
     -> service hello-fastapi      http://hello-fastapi:8000
```

The three hello services have one router each, all in [traefik/dynamic/hello.yml](traefik/dynamic/hello.yml):

| Public path | Router rule | Middleware | Reaches |
| --- | --- | --- | --- |
| `/fastapi/…` | ``PathPrefix(`/fastapi/`)`` | `strip-fastapi` | `http://hello-fastapi:8000/…` (uvicorn) |
| `/flask/…` | ``PathPrefix(`/flask/`)`` | `strip-flask` | `http://hello-flask:8000/…` (gunicorn) |
| `/django/…` | ``PathPrefix(`/django/`)`` | `strip-django` | `http://hello-django:8000/…` (gunicorn) |

### Two kinds of configuration

| File | Holds | When it changes |
| --- | --- | --- |
| [traefik/traefik.yml](traefik/traefik.yml) (static) | entrypoints (ports), providers, tracing, dashboard, ping | restart Traefik (`make hello-up` after `make hello-down`) |
| [traefik/dynamic/*.yml](traefik/dynamic/) (dynamic) | routers, middlewares, services | reloaded on save, no restart |

The whole `traefik/` directory is mounted, not single files. Editors save by writing a new file and renaming it over the old one, and a single-file bind mount keeps showing the old file, so the file watcher would never see the change.

`PathPrefix` compares strings, not path segments: `PathPrefix(`/fastapi`)` also matched `/fastapiX/hello`. Rules end in `/` for that reason.

### How one trace crosses two services

1. Traefik starts a server span for the request and a client span (`ReverseProxy`) for the call to the service.
2. It adds a W3C `traceparent` header to the forwarded request: `00-<trace id>-<client span id>-01`.
3. The service's OpenTelemetry instrumentation reads that header and makes its own server span a child of Traefik's client span, instead of starting a new trace.

Both send their spans to `lgtm:4318` on their own, and Tempo puts them together by trace id:

```
traefik        GET            SERVER   7.4 ms
  traefik      ReverseProxy   CLIENT   6.9 ms
    hello-fastapi  GET /hello SERVER   2.0 ms
```

### The exit check: one trace through all three frameworks

`curl localhost:8080/django/chain` goes through every framework. Each service finds the next in its `NEXT_URL` (Compose) and calls it **directly** by Compose name, not back through Traefik:

```
traefik        GET              SERVER
  traefik      ReverseProxy     CLIENT
    hello-django  GET chain     SERVER
      hello-django  GET         CLIENT   urllib, adds traceparent
        hello-flask   GET /chain  SERVER
          hello-flask   GET       CLIENT   urllib, adds traceparent
            hello-fastapi GET /hello SERVER (+ 2 ASGI send spans)
```

The services' outgoing calls join the trace through `opentelemetry-instrumentation-urllib`, with no tracing code. `make exit-check` passes only if every parent link is there and Loki has a log line with the trace id from each service. With a service stopped, the request gets 502, every span on the path is marked ERROR, and the check fails naming the missing link.

Traefik also continues a trace that arrives with a `traceparent`. `make trace-check` ([trace_check.py](trace_check.py)) uses that: it makes its own trace id, sends the request with it, then asks Tempo for exactly that trace until the service's server span appears as a child of a Traefik span. An unknown route (404), a stopped service (502) and a trace without the parent link all fail. A public edge should not trust a client's trace context. See ADR-0004.

### Security

- Ports on `127.0.0.1` only, like everything else. The dashboard and API (`:8081`) have no login.
- No Docker socket: routes come from files, not container labels.
- Runs as uid 65534 (nobody), not root. Ports above 1024 need no privileges.
- `aliasHeadersStrategy: delete` on `web`: drops headers whose name aliases another one (`X_Auth_User` for `X-Auth-User`). WSGI servers (Django, Flask) read both as `HTTP_X_AUTH_USER`, so a client could spoof a header the gateway sets.
- Version checks and anonymous usage stats are off.

### Numbers (day 3)

| What | Value |
| --- | --- |
| Idle memory: Traefik / hello-fastapi (process memory) | 24 MiB / 47 MiB |
| Latency, 100 requests, direct / through Traefik (p50) | 2.8–3.0 ms / 3.5–4.5 ms |
| Latency, same (p95) | 4.0–4.6 ms / 6.3–6.7 ms |
| `make hello-up` to healthy | 6.3 s |

Latency was measured from a throwaway container on the Compose network, so both paths have the same client.

### Numbers (day 4)

| What | Value |
| --- | --- |
| Images: hello-flask / hello-django | 138 MB / 165 MB |
| Process memory, main + worker: hello-flask / hello-django | 15 + 26 MiB / 13 + 30 MiB |
| Latency p50, direct / through Traefik, round 2: Flask / Django | 3.7 / 7.8 ms / 6.1 / 7.0 ms |

The laptop had 9 GiB in swap, so these latencies are noisy (round 1 was up to 2× slower). The direct calls to Django send `Host: localhost`; with its Compose name as host Django answers 400.

### Numbers (day 5)

| What | Value |
| --- | --- |
| Spans per chain request | 9: traefik 2, hello-django 2, hello-flask 2, hello-fastapi 3 |
| Latency through Traefik, `/django/hello` vs `/django/chain` (p50 / p95) | 5.3–6.3 / 8.3–11.1 ms vs 15.5–18.0 / 19.7–22.8 ms |

### Redpanda dashboard

Run `make up`, then `make obs-up` and `make broker-check`. Open [RideMesh · Redpanda](http://localhost:3000/d/ridemesh-redpanda) in Grafana. Prometheus scrapes the broker's internal `/public_metrics` endpoint every 10 seconds. The dashboard shows scrape success, broker count, total and unavailable partitions, and one-minute rates for produced and fetched records in the Kafka namespace.

Starting only the hello services leaves the broker offline unless the core stack was already running. In that case the scrape reports 0. Start the core stack with `make up` to restore it. When upgrading the LGTM image, compare [prometheus.yaml](monitoring/prometheus.yaml) with the new image defaults and preserve the Redpanda scrape job.

### Rider and driver stack

`make rides-up` builds the Identity and Trips images, runs migrations, creates trips.v1 if absent and starts two workers using the Trips image. The relay delivers outbox events. Dispatch consumes them with the dispatch-v1 group. Both use the trips application role. Redis holds online positions. The driver endpoint asks Identity for approval over the Compose network.

Read the [two-window demo guide](../docs/rider-guide.md) and [dispatch notes](../docs/design/dispatch.md) for the test commands. Run `make logs s=dispatch` for consumer errors. `make broker-recovery` temporarily stops this stack's broker and restarts it. Do not run it alongside a demonstration. Use `make up` to restore the broker if the recovery script is interrupted.

### Live updates and fleet checks

The realtime container serves WebSockets behind Traefik at /live. It uses the Trips image with only the public verification key and Redis connectivity. Run `make offers-check` to test the gateway and two-driver reassignment. The test takes at least 16 seconds to allow a real offer to expire.

`make fleet` runs a temporary Redis instance on an ephemeral loopback port, then stops the instance on exit. It leaves the application driver pool untouched. See the [offer and pricing notes](../docs/design/offers.md) for configuration and scope.

## Mock settlement

Run `make rides-up` to migrate the payments database and launch the API and worker. Sign in again to obtain a token with the payments audience. A fresh payments-v1 group reads retained trip completions, including earlier local demo rides. No external processor is involved.

For a controlled local failure exercise, set one worker variable when starting the stack. `MOCK_FAILURE_PERCENT=100 make rides-up` declines new captures. `MOCK_TIMEOUT_PERCENT=100 make rides-up` loses the first response after the mock records a capture. `MOCK_LATENCY_MS` adds up to 1,000 ms per attempt. Defaults are zero. These settings affect all new demo rides on this stack. Restore defaults with `make rides-up` after clearing any overrides. Retry failed fares in the rider receipt.

Run `make payments-check` for a persistent synthetic ride and refund. Run `make payments-load` to test settlement using temporary tables and deterministic failures. See the [payments guide](../docs/payments-guide.md).

## Support and payment recovery

See the [staff workflow and recovery guide](../docs/support-guide.md) for the Trips dashboard, synthetic cases, read-only audit and single-payment repair commands.

## Scheduled ride operations

After `make rides-up`, run `make ride-health` to flag schedules, pending trip events or expired offers delayed by more than 60 seconds. Check `make ps` as well, since an idle queue alone does not establish worker health. Use `make planning-check` for a synthetic ride and `make schedule-recovery-check` for a rolled-back timing exercise. See the [planning guide](../docs/planning-guide.md).

## Local web deployment

Use `make deploy-local` for a compiled browser bundle behind the same Traefik gateway. See the [operator guide](../docs/mobility-guide.md) for the deployment steps and concurrent quote checks.

## Backup and release checks

See the [recovery runbook](../docs/design/recovery.md) and [command guide](../docs/phase-seven.md) before using the snapshot, restore and deployment checks.
