# RideMesh contributor guide

RideMesh is a local ride-hailing demo. Run commands from the repository root.
Check the working tree before editing and preserve unrelated changes.

## Where to work

- `apps/rider-web/` contains the React and TypeScript rider and driver interface.
  Start with `main.tsx`. Map controls live in `LiveMap.tsx` and wallet views in `Payments.tsx`.
- `services/identity/` owns authentication and driver approval.
- `services/trips/src/trips/` owns booking, pricing, dispatch, tracking and trip events.
  Django schema changes need a migration in `migrations/`.
- `services/payments/src/payments/` owns payment processing, the journal and demo wallet.
- `contracts/openapi/` describes HTTP APIs. Update `contracts/events/` when event payloads change.
- `platform/compose.yaml` defines the local stack. Integration checks live in `platform/`.
  See `deploy/README.md` for the separate AWS preview and image publishing workflows.

## Build and verify

Use Docker Engine with Compose v2, uv and Node.js 22. The Makefile selects the
default Docker context. Run `make help` for available targets.

- Run `uv run pytest -q` for unit tests. Check Python with `uv run ruff check .`,
  `uv run ruff format --check .` and `uv run pre-commit run mypy --all-files`.
- For a frontend build, run `npm ci --prefix apps/rider-web` followed by
  `npm --prefix apps/rider-web run build`.
- For interactive development, run `make rides-up` then `make rider`.
- For a full local build, run `make deploy-local`. It runs tests, builds the UI,
  starts services, applies migrations and checks health. Open http://127.0.0.1:8080/
  unless `TRAEFIK_PORT` is overridden in `.env`.
- Run relevant integration checks against the local stack. These create synthetic data.
  Use `make phase-nine-check planning-check` for reservations, `make pool-check chat-check`
  for shared rides and messaging, `make phase-seven-check reconcile` for wallet and
  settlement changes, and `make admin-check ride-health` for operations.

## Implementation conventions

- Preserve rider ownership checks and idempotency on retries. Keep booking changes
  and their outbox records in one transaction. Each recurring ride has its own lifecycle.
- Store monetary amounts as integer paise. Verify capture and refund paths together.
- Keep generated credentials, local environment files, backups and dependency directories
  out of commits. Use synthetic accounts for local testing.
- Document user-visible changes in `docs/rider-guide.md`. For a milestone, update
  the walkthrough, PDFs, `docs/daily/` index and root README as appropriate.
- When asked to commit, describe the change clearly and omit GPT co-author trailers.
  Report which checks ran and distinguish local validation from live deployment.
