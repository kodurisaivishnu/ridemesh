# Build from the repo root, because uv.lock lives there:
#   docker build -f services/hello-django/Dockerfile .
# (make hello-up does this through Compose.) Same two stages as hello-flask's Dockerfile;
# only the package name, DJANGO_SETTINGS_MODULE and the CMD differ.

# Same Python image in both stages: a venv's bin/python links to the interpreter that built
# it, so the runtime stage needs that interpreter at the same path.
ARG PYTHON_IMAGE=python:3.13.16-slim-trixie

# --- Stage 1: install the service and its locked dependencies into /app/.venv ---
FROM ${PYTHON_IMAGE} AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /src

# Dependencies first, in their own layer, so a code change rebuilds in seconds.
COPY pyproject.toml uv.lock ./
COPY services/hello-django/pyproject.toml services/hello-django/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package hello-django --no-install-workspace

# Then the code, copied into the venv (--no-editable), so the venv works on its own.
COPY services/hello-django services/hello-django
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --package hello-django --no-editable

# --- Stage 2: just Python and the venv; no uv, no source tree, no build cache ---
FROM ${PYTHON_IMAGE}
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=hello_django.api.settings
# DJANGO_SETTINGS_MODULE must exist before opentelemetry-instrument runs: the Django
# instrumentation reads the settings at start-up to add its middleware.
USER app
EXPOSE 8000

# Same as hello-flask: the SDK starts in gunicorn's main process and survives the fork to the
# worker (os.register_at_fork). One worker: scale with containers (ADR-0004).
# --worker-tmp-dir: the worker heartbeat file goes in RAM (/dev/shm), not on the container's
# overlay filesystem, where a slow disk can make gunicorn think the worker is stuck.
CMD ["opentelemetry-instrument", "gunicorn", "--bind", "0.0.0.0:8000", "--workers", "1", \
     "--worker-tmp-dir", "/dev/shm", "hello_django.api.wsgi:application"]
