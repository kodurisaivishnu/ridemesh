# Daily Log

One file per working day: what we planned, what we did, what we measured, and what we learned. Together with `docs/incidents/` and `docs/adr/`, this log is the record of how RideMesh was built.

## How to use it

1. **Start of day (5 min):** copy `_template.md` to `day-NNN-YYYY-MM-DD.md`, write the goal and the task list. Take the tasks from the plan's phase table.
2. **During the day:** tick tasks as they finish. Note problems the moment they happen, not later.
3. **End of day (10 min):** fill in *Done*, *Numbers*, *Problems and learnings*, and *Tomorrow*. Add a row to the index below.
4. Unfinished tasks move to tomorrow's plan. Never delete them silently.
5. No numbers, no done: if a task produced a measurement (memory, latency, rows, rps), it goes in *Numbers*.

File names use a three-digit day number so they sort in order: `day-001-2026-10-11.md`.

## Index

| Day | Date | Phase | Focus | Status |
| --- | --- | --- | --- | --- |
| [001](day-001-2026-10-11.md) | 2026-10-11 | 0 Foundations | Tools, repo layout, core infra in Compose, templates | Done; templates, ADR-0001 and token revoke moved to 002 |
| [002](day-002-2026-10-12.md) | 2026-10-12 | 0 Foundations | Day 1 carry-over, observability stack (traces, metrics, logs in Grafana), ADR-0001 to 0003 | Done; token revoke moved to 003 |
| [003](day-003-2026-10-13.md) | 2026-10-13 (worked 10-15) | 0 Foundations | Traefik and the FastAPI hello service, one trace through both; ADR-0004 | Done; token revoke and push still open |
| [004](day-004-2026-10-27.md) | 2026-10-27 (worked 11-28) | 0 Foundations | Flask and Django hello services behind Traefik, traced; gunicorn and zero-code tracing | Done; actual hours not recorded |
| [005](day-005-2026-11-29.md) | 2026-11-29 | 0 Foundations | Phase 0 exit check: one request through Django → Flask → FastAPI, one trace | Done; Day 4 hours and workspace file still open |
| [006](day-006-2026-12-24.md) | 2026-12-24 | 0 Foundations | Event catalog, outbox and H3 decisions, Redpanda monitoring | Done |
| [007](day-007-2026-12-24.md) | 2026-12-24 | 0 → 1 | Identity, Trips, React rider demo and booking retry checks | First booking flow complete |
| [008](day-008-2026-12-24.md) | 2026-12-24 | 1 | Session renewal, driver review, cancellation, relay, admin and sustained load test | Demo verified |
| [009](day-009-2026-12-24.md) | 2026-12-24 | 2 | H3, availability, live map, dispatch, completion and Kafka recovery | Two-browser demo verified |
| [010](day-010-2026-12-24.md) | 2026-12-24 | 2 | WebSockets, timed offers, reassignment, quotes and fleet simulation | Local demo and isolated fleet verified |
| [011](day-011-2026-12-24.md) | 2026-12-24 | 3 | Mock payments, receipts, driver earnings and reversals | Browser, replay, concurrency and isolated settlement checks passed |
| [012](day-012-2026-12-24.md) | 2026-12-24 | 4 | Reviews, notifications, support dashboard and payment reconciliation | Browser, access and recovery checks passed |
| [013](day-013-2026-12-24.md) | 2026-12-24 | 5 | Scheduling, discounts, saved places, driver metrics, CSV and monitoring | Live planning and recovery checks passed |
| [014](day-014-2026-12-24.md) | 2026-12-24 | 6 | Road routes, vehicle classes, safety, sharing, reviews, analytics and deployment | Local deployment and load tests verified |
| [015](day-015-2026-12-27.md) | 2026-12-27 | 7 | Ordered stops, wallets, driver bonuses, risk review, recovery and deployment checks | Local stack and restore drill verified |
| [016](day-016-2026-12-27.md) | 2026-12-27 | 8 | In-app ride messages | Browser and reassignment checks passed |
| [017](day-017-2026-12-27.md) | 2026-12-27 | 8 | Two-seat pooling, forecasts, heatmap and delivery workflow | Local integration and cloud template checks passed |
| [018](day-018-2026-12-27.md) | 2026-12-27 | 9 | Landmark selection, weekly reservations, dispatch ranking, cashback, admin and private preview | Local checks passed, AWS untested |
