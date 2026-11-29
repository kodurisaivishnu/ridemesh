# hello-django

Phase 0 hello service: one plain Django route under gunicorn, behind Traefik, traced with OpenTelemetry. Throwaway; Identity and Trips (Phase 1, with DRF) start from what it teaches. Decisions: [ADR-0004](../../docs/adr/0004-service-skeleton-and-gateway.md).

| Route | Returns |
| --- | --- |
| `GET /hello` | `{"service": "hello-django", "message": "hello", "time": "<UTC ISO 8601>"}`, and logs `said hello` |
| `GET /healthz` | `{"status": "ok"}`; used by the healthcheck, left out of traces |
| `GET /chain` | calls `NEXT_URL` (hello-flask's `/chain` in Compose) and returns `{"service": "hello-django", "next": <its answer>}`; logs `chain step`. 502 if the call fails. The start of the Phase 0 exit check: `make exit-check` |

Other methods get 405 (`require_GET`); an unknown `Host` header gets 400 (see below).

## Run it in the stack (traced)

```bash
make hello-up                            # builds the image; starts lgtm, Traefik and the hello services
curl localhost:8080/django/hello         # through Traefik; the service has no published port
make trace-check path=/django/hello      # proves Traefik and this service share one trace
make logs s=hello-django                 # each "said hello" line shows its trace_id
```

## Run it on the laptop

Under gunicorn, with tracing (`make obs-up` first). `wsgi.py` defaults `DJANGO_SETTINGS_MODULE`, so no variable is needed for gunicorn itself; the instrumentation needs it set before it starts:

```bash
DJANGO_SETTINGS_MODULE=hello_django.api.settings \
OTEL_SERVICE_NAME=hello-django OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf \
OTEL_PYTHON_LOG_CORRELATION=true OTEL_PYTHON_EXCLUDED_URLS=healthz \
uv run opentelemetry-instrument gunicorn --workers 1 hello_django.api.wsgi:application
```

There is no `manage.py`: nothing here needs migrations or `runserver`.

## Test

```bash
uv run pytest services/hello-django
```

`tests/conftest.py` does what pytest-django would: sets `DJANGO_SETTINGS_MODULE`, calls `django.setup()`, and `setup_test_environment()` (which allows the test client's `Host: testserver`). The tests then use Django's test `Client`, in-process.

## The code, file by file

All of it is in `src/hello_django/api/`:

| File | What it is |
| --- | --- |
| `settings.py` | Django's configuration, read once at start-up from `DJANGO_SETTINGS_MODULE` |
| `urls.py` | the URL table: path → view function |
| `views.py` | the two view functions; a view takes an `HttpRequest` and returns an `HttpResponse` |
| `wsgi.py` | the object gunicorn loads, `application`, made by `get_wsgi_application()` |

How a request flows: gunicorn's worker calls `application(environ, start_response)` → Django builds an `HttpRequest` → runs the middleware list (here only OpenTelemetry's, added at start-up) → looks up the path in `urls.py` → calls the view → returns its `JsonResponse`.

## Settings worth knowing

- **As little Django as possible:** no installed apps, no middleware, no database. So no admin, auth, sessions or CSRF.
- **`DEBUG = False`:** a debug error page shows settings and source code to whoever sent the request.
- **`ALLOWED_HOSTS = ["localhost", "127.0.0.1"]`:** Django answers 400 to any other `Host` header. Through Traefik the host is the client's (`localhost:8080`; the port is ignored); the healthcheck uses `127.0.0.1`. A direct call from another container, `http://hello-django:8000/`, carries `Host: hello-django:8000` and gets **400** (seen on Day 4).
- **No `SECRET_KEY`:** only signing (sessions, CSRF, password reset, signed cookies) reads it, and none of that is installed. Anything that does read it fails loudly with `ImproperlyConfigured`.
- **No trailing slashes** (`/hello`, not `/hello/`), to match the other two services. The redirect to the slash version comes from `CommonMiddleware`, which is not installed.
- **`DJANGO_SETTINGS_MODULE` in the Dockerfile `ENV`:** the Django instrumentation reads the settings when `opentelemetry-instrument` starts, to insert its middleware, which is before `wsgi.py` runs.

## Type checking

mypy strict uses `django-stubs` (type hints for Django) **without** its mypy plugin. The plugin needs one settings module, and Phase 1 will have two Django services in one repo.

gunicorn and the fork work exactly as in [hello-flask](../hello-flask/README.md#how-it-runs); `/chain` and its tracing as in [hello-flask](../hello-flask/README.md#the-chain-day-5).
