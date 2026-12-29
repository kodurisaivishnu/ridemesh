# Local development stack. `make` or `make help` lists the targets.

# Use the native Docker Engine for this project only: no VM, so far less memory than Docker
# Desktop. This does not change the Docker context for anything else on the laptop.
export DOCKER_CONTEXT := default

COMPOSE := docker compose --env-file .env -f platform/compose.yaml
# Also sees services behind a profile (observability, hello). Used by every target except `up`,
# so `make up` starts only the core stack while `down`, `ps` and `stats` cover everything.
COMPOSE_ALL := $(COMPOSE) --profile observability --profile hello --profile rides

.DEFAULT_GOAL := help
.PHONY: help up down ps logs psql redis-cli rpk stats nuke obs-up obs-down otel-smoke \
	hello-up hello-down trace-check exit-check broker-check

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

# Created only when missing, so existing passwords are never overwritten
# (Postgres keeps the passwords it was first started with).
.env:
	@sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$$(tr -dc a-f0-9 </dev/urandom | head -c 32)/" \
	     -e "s/^SERVICE_DB_PASSWORD=.*/SERVICE_DB_PASSWORD=$$(tr -dc a-f0-9 </dev/urandom | head -c 32)/" \
	     .env.example > .env
	@echo "Created .env with random passwords (git-ignored)."

up: .env ## Start Postgres, Redis and Redpanda; waits until all are healthy
	$(COMPOSE) up -d --wait

down: ## Stop all containers, observability included (data is kept)
	$(COMPOSE_ALL) down

ps: ## Show containers and their health
	$(COMPOSE_ALL) ps

logs: ## Follow logs; one service: make logs s=postgres
	$(COMPOSE_ALL) logs -f $(s)

psql: ## psql as the admin user; another database: make psql db=trips
	$(COMPOSE) exec postgres sh -c 'psql -U "$$POSTGRES_USER" -d $(or $(db),postgres)'

redis-cli: ## Open redis-cli
	$(COMPOSE) exec redis redis-cli

rpk: ## Run an rpk command, e.g. make rpk args="topic list"
	$(COMPOSE) exec redpanda rpk $(args)

stats: ## Memory and CPU per container
	docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' $$($(COMPOSE_ALL) ps -q)

nuke: ## Stop the containers and DELETE all their data
	$(COMPOSE_ALL) down -v

obs-up: .env ## Start Grafana and the OTel collector, Prometheus, Loki, Tempo; waits until healthy
	$(COMPOSE_ALL) up -d --wait lgtm
	@echo "Grafana: http://localhost:$$(grep -E '^GRAFANA_PORT=' .env | cut -d= -f2 | grep . || echo 3000)"

obs-down: ## Stop the observability stack (data is kept)
	$(COMPOSE_ALL) down lgtm

broker-check: .env ## Check the Redpanda dashboard after make up and make obs-up
	GRAFANA_URL=http://localhost:$$(grep -E "^GRAFANA_PORT=" .env | cut -d= -f2 | grep . || echo 3000) uv run python platform/broker_check.py

otel-smoke: ## Send a test span, metric and log line to the observability stack
	uv run python platform/otel_smoke.py

# One hello service per framework (Phase 0).
HELLO := hello-fastapi hello-flask hello-django

# Not the core stack: the hello services need only observability. --build rebuilds the
# images when their code changed (seconds, thanks to the layer cache).
hello-up: .env ## Build and start Traefik and the hello services, with observability; waits until healthy
	$(COMPOSE_ALL) up -d --wait --build lgtm traefik $(HELLO)
	@echo "Try: curl localhost:$$(grep -E '^TRAEFIK_PORT=' .env | cut -d= -f2 | grep . || echo 8080)/fastapi/hello  (or /flask/hello, /django/hello)"

hello-down: ## Stop Traefik and the hello services (observability keeps running)
	$(COMPOSE_ALL) down traefik $(HELLO)

trace-check: ## One trace through Traefik and a service, checked in Tempo; another route: make trace-check path=/flask/hello
	uv run python platform/trace_check.py $(path)

# The Phase 0 exit check: one request through all three frameworks, one trace, logs joined.
exit-check: ## One request: Traefik -> Django -> Flask -> FastAPI; fails unless Tempo shows one chained trace
	uv run python platform/trace_check.py --chain traefik,hello-django,hello-flask,hello-fastapi /django/chain

.PHONY: rides-up rides-check rider
rides-up: up ## Build, migrate and start Identity, Trips and Payments behind Traefik
	uv run python platform/dev_keys.py
	$(COMPOSE_ALL) build identity trips payments
	$(COMPOSE_ALL) run --rm --no-deps -T -e DB_USER=identity_owner identity django-admin migrate --noinput
	$(COMPOSE_ALL) run --rm --no-deps -T -e DB_USER=trips_owner trips django-admin migrate --noinput
	$(COMPOSE_ALL) run --rm --no-deps -T -e DB_USER=payments_owner payments python -m payments.db
	$(COMPOSE) exec -T redpanda rpk topic create payments.v1 -p 3 -r 1 --if-not-exists
	$(COMPOSE) exec -T redpanda rpk topic create trips.v1 -p 3 -r 1 --if-not-exists
	$(COMPOSE_ALL) up -d --wait traefik lgtm identity trips trip-relay dispatch realtime payments payment-worker

rides-check: ## Exercise rider registration, authentication and concurrent booking
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/rides_check.py

rider: ## Run the rider UI at http://127.0.0.1:5173 after make rides-up
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) npm --prefix apps/rider-web run dev

.PHONY: rides-burst
rides-burst: ## Send 100 booking requests with the same key and check for duplicates
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python load/rider.py

.PHONY: lifecycle-check rides-load identity-admin trips-admin
lifecycle-check: ## Verify sessions, driver application, cancellation and Kafka delivery
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/lifecycle_check.py

rides-load: ## Create distinct synthetic bookings at 100/s for 30s by default
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python load/bookings.py $(args)

identity-admin trips-admin: ## Create a local Django administrator interactively
	$(COMPOSE_ALL) exec $(@:-admin=) django-admin createsuperuser

.PHONY: dispatch-check demo-driver
dispatch-check: ## Verify driver matching, tracking, redelivery and trip guards
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/dispatch_check.py

demo-driver: ## Create a new approved local demo driver and print credentials
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/dispatch_check.py --demo-driver --category $(if $(CATEGORY),$(CATEGORY),STANDARD)

.PHONY: broker-recovery
broker-recovery: ## Temporarily stop local Redpanda and verify retry and duplicate handling
	bash chaos/broker-recovery.sh

.PHONY: fleet
fleet: ## Simulate 1,000 moving drivers in a temporary Redis container
	bash load/fleet.sh $(args)

.PHONY: offers-check
offers-check: ## Check signed quotes, sockets, declines, timeouts and pre-pickup replacement
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/offers_check.py

.PHONY: payments-load
payments-load: ## Settle 10,000 trips in temporary tables with 10% first-attempt failures
	DB_HOST=127.0.0.1 DB_PORT=$$(sed -n 's/^POSTGRES_PORT=//p' .env) DB_PASSWORD=$$(sed -n 's/^SERVICE_DB_PASSWORD=//p' .env) DB_USER=payments_owner uv run python load/settlement.py

.PHONY: payments-check
payments-check: ## Complete a mock trip and verify duplicate charges and concurrent refunds
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/payments_check.py

.PHONY: reconcile
reconcile: ## Audit mock payments or recover one recorded operation with RECOVER=<payment UUID>
	DB_HOST=127.0.0.1 DB_PORT=$$(sed -n 's/^POSTGRES_PORT=//p' .env) DB_PASSWORD=$$(sed -n 's/^SERVICE_DB_PASSWORD=//p' .env) uv run python -m payments.reconcile $(if $(RECOVER),--recover "$(RECOVER)")

.PHONY: care-check reconcile-check
care-check: ## Verify private reviews, case creation, validation and replay on a test ride
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/care_check.py

reconcile-check: ## Simulate interrupted payment posting using disposable tables
	DB_HOST=127.0.0.1 DB_PORT=$$(sed -n 's/^POSTGRES_PORT=//p' .env) DB_PASSWORD=$$(sed -n 's/^SERVICE_DB_PASSWORD=//p' .env) DB_USER=payments_owner uv run python load/reconcile.py

.PHONY: ride-health planning-check
ride-health: ## Report overdue scheduled rides, stalled outbox events and stale offers
	$(COMPOSE_ALL) exec -T trips django-admin ride_health

planning-check: ## Verify scheduling, discounted dispatch, saved places, exports and driver totals
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/planning_check.py

.PHONY: schedule-recovery-check
schedule-recovery-check: ## Verify missed and partial dispatch windows in a rolled-back transaction
	$(COMPOSE_ALL) exec -T trips python - < platform/schedule_recovery.py

.PHONY: deploy-local mobility-check quote-load
deploy-local: ## Test, build and deploy the local web bundle and APIs through Traefik
	uv run pytest -q
	npm ci --prefix apps/rider-web --prefer-offline --no-audit --no-fund
	npm --prefix apps/rider-web run build
	$(MAKE) rides-up
	$(COMPOSE_ALL) up -d --build --wait rider-static
	$(MAKE) ride-health
	@port=$$(sed -n 's/^TRAEFIK_PORT=//p' .env); url="http://127.0.0.1:$${port:-8080}/"; curl --retry 5 --retry-all-errors -fsS "$$url" | grep -q 'RideMesh' && echo "RideMesh running at $$url"

mobility-check: ## Check category isolation, road quotes and temporary sharing
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/mobility_check.py

quote-load: ## Exercise 240 local road quotes in three concurrency tiers
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/mobility_check.py --load

.PHONY: admin-check
admin-check: ## Exercise staff review and reporting inside transactions that roll back
	$(COMPOSE_ALL) exec -T identity python - < platform/admin_check.py
	$(COMPOSE_ALL) exec -T trips python - < platform/admin_check.py

.PHONY: backup backup-loop restore-check phase-seven-check
backup: ## Create a private snapshot of the three application databases
	bash deploy/recovery.sh backup

backup-loop: ## Run daily local snapshots in the foreground until stopped
	bash deploy/recovery.sh daily

restore-check: ## Restore a snapshot to isolated PostgreSQL, optionally ARCHIVE=.backups/...
	bash deploy/recovery.sh drill "$(ARCHIVE)"

phase-seven-check: ## Exercise stops, wallet, bonuses, fraud flags and refund reversal
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/phase_seven_check.py

.PHONY: release-check production-check
release-check: ## Check local build inputs, deployed migrations, services and recovery
	uv lock --check
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q
	$(COMPOSE_ALL) config -q
	$(COMPOSE_ALL) exec -T identity django-admin migrate --check
	$(COMPOSE_ALL) exec -T trips django-admin migrate --check
	$(MAKE) ride-health
	$(MAKE) reconcile
	$(MAKE) restore-check

production-check: ## Report deployment warnings for both Django services and fail on any warning
	@status=0; for service in identity trips; do \
	  echo "Checking $$service"; \
	  $(COMPOSE_ALL) exec -T $$service django-admin check --deploy --fail-level WARNING || status=1; \
	done; exit $$status

.PHONY: https-config-check
https-config-check: ## Validate opt-in HTTPS settings in separate processes on the built images
	@for service in identity trips; do \
	  echo "Checking HTTPS settings for $$service"; \
	  $(COMPOSE_ALL) exec -T -e RIDEMESH_HTTPS=1 -e RIDEMESH_HSTS_PRELOAD=1 -e ALLOWED_HOSTS=staging.example.invalid $$service django-admin check --deploy --fail-level WARNING || exit 1; \
	done

.PHONY: chat-check
chat-check: ## Check ride chat access, retries, replacement and cancellation cleanup
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/chat_check.py

.PHONY: pool-check
pool-check: ## Verify pooled booking, cancellation, settlement and driver demand
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/pool_check.py

.PHONY: phase-nine-check
phase-nine-check: ## Verify weekly reservations and cancellation through the gateway
	TRAEFIK_PORT=$$(sed -n 's/^TRAEFIK_PORT=//p' .env) uv run python platform/phase_nine_check.py
