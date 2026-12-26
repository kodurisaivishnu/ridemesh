# ADR-0005 — Publish durable changes through a transactional outbox

- **Status** Accepted
- **Date decided** 2026-12-24
- **Related** [Event catalog](../../contracts/events/README.md)

## Context

If Trips saves a request and the broker goes down before publication, Dispatch never receives the request. Publishing first can send a driver to a trip that rolls back.

## Decision

Write the state transition and an outbox row in the same Postgres transaction. Store the serialized envelope, stable event ID, topic, key and per-aggregate sequence. Rollback removes both writes.

Start with a polling relay per database. Claim the oldest pending row per aggregate with a bounded lease. Publish using the saved key and mark the row sent only after broker acknowledgment. Back off on failure. Keep later rows for that aggregate pending until the earlier row succeeds. Monitor pending count and oldest pending age.

A crash after acknowledgment can cause a duplicate. Each durable consumer inserts a unique (consumer, event ID) receipt in the same transaction as its local change, then commits its broker offset. Use a stable payment operation key at the external gateway too. Acknowledge failed messages only after durable retry or dead-letter handoff.

Ephemeral GPS samples have no Postgres transaction. Realtime streams them directly and Location expires stale positions.

## Alternatives considered

Direct dual writes leave a failure window. Change data capture could replace polling but introduces another component to operate.

## Consequences

A broker outage delays delivery while committed requests remain recoverable. We need retention for sent rows, lease recovery and duplicate tests.

## Revisit when

Measure relay lag and database load at 100 requests per second in Phase 1. Evaluate change data capture if polling dominates database work or misses the dispatch latency budget.
