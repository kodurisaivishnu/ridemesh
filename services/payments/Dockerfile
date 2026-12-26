FROM python:3.13.16-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/app/.venv UV_LINK_MODE=copy
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY services/payments/pyproject.toml services/payments/
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --package payments --no-install-workspace
COPY services/payments services/payments
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --package payments --no-editable

FROM python:3.13.16-slim-trixie
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH
USER app
CMD ["sh","-c","exec opentelemetry-instrument gunicorn --no-control-socket --bind 0.0.0.0:8000 --threads 4 --worker-tmp-dir /dev/shm payments.api:app"]
