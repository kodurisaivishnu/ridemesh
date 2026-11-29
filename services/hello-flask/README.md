# hello-flask

Phase 0 hello service: one Flask route under gunicorn, behind Traefik, traced with OpenTelemetry. Throwaway; it exists to prove that zero-code tracing works for a WSGI app under gunicorn. Decisions: [ADR-0004](../../docs/adr/0004-service-skeleton-and-gateway.md).

| Route | Returns |
| --- | --- |
| `GET /hello` | `{"service": "hello-flask", "message": "hello", "time": "<UTC ISO 8601>"}`, and logs `said hello` |
| `GET /healthz` | `{"status": "ok"}`; used by the healthcheck, left out of traces |
| `GET /chain` | calls `NEXT_URL` (hello-fastapi's `/hello` in Compose) and returns `{"service": "hello-flask", "next": <its answer>}`; logs `chain step`. 502 if the call fails, 500 if `NEXT_URL` is not set. Part of the Phase 0 exit check |

## Run it in the stack (traced)

```bash
make hello-up                            # builds the image; starts lgtm, Traefik and the hello services
curl localhost:8080/flask/hello          # through Traefik; the service has no published port
make trace-check path=/flask/hello       # proves Traefik and this service share one trace
make logs s=hello-flask                  # each "said hello" line shows its trace_id
```

## Run it on the laptop

While coding, without tracing, reloading on save (Flask's development server):

```bash
uv run flask --app hello_flask.api.app run --reload
```

With tracing, under gunicorn as in the container (`make obs-up` first):

```bash
OTEL_SERVICE_NAME=hello-flask OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf \
OTEL_PYTHON_LOG_CORRELATION=true OTEL_PYTHON_EXCLUDED_URLS=healthz \
uv run opentelemetry-instrument gunicorn --workers 1 hello_flask.api.app:app
```

## Test

```bash
uv run pytest services/hello-flask
```

The tests use Flask's `app.test_client()`, which calls the app in the same process: no server, no network.

## How it runs

The container's command is `opentelemetry-instrument gunicorn --workers 1 ... hello_flask.api.app:app`.

- **WSGI** is Python's standard interface between a web server and a synchronous app: the server calls the app once per request, and the call returns the response. Flask (and Django) are WSGI apps; FastAPI is ASGI, the async version.
- **gunicorn** is the WSGI server. It starts a **main** process that opens the port and then **forks** a **worker** process that imports the app and answers requests, one at a time. If the worker crashes or hangs, the main process starts a new one.
- **The fork and tracing.** `opentelemetry-instrument` starts the OpenTelemetry SDK in the main process, before the fork. The SDK sends spans from a background thread, and a forked child keeps no threads. The SDK registers `os.register_at_fork` handlers that start a new export thread in the child, so the worker's spans reach Tempo. Checked on Day 4.
- `--worker-tmp-dir /dev/shm`: gunicorn's worker heartbeat file lives in memory, not on the container's overlay filesystem, where slow writes can make gunicorn think the worker is stuck and kill it.

## The chain (Day 5)

`/chain` calls the next service with stdlib `urllib.request.urlopen(NEXT_URL, timeout=2)`. `opentelemetry-instrumentation-urllib` wraps that call: it opens a CLIENT span and adds a `traceparent` header, so the next service's server span joins this trace as its child. The timeout matters because one sync worker serves every request: a hung downstream without one would hang the service. `make exit-check` tests the whole chain.

There is no OpenTelemetry code in `src/`. The Flask instrumentation (built on the generic WSGI one) creates a server span per request and continues the `traceparent` Traefik sends.
