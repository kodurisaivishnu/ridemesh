# Phase 7 engineering and recovery notes

## Data flow

Trips migration 0009 stores ordered stops, the last confirmed index and staff-only risk fields. Quotes use the ordered list. Each leg contributes to total distance before the base fee, multiplier and promotion are applied once. The driver confirms one-based indices under the trip row lock. Retries of an older index leave progress unchanged. CSV exports include stops_json and reached.

Payments migration 002 stores stop_count on the payment, defaulting to zero for older events. The journal moves the bonus from the platform share to the driver. Refunds negate the original journal. Recovery compares the expected split with the posted amounts. The wallet combines rider journal entries with immutable simulated credits. Never add the bonus to the receipt's driver share a second time.

Use a fresh UUID per intended credit and reuse it on retry. A unique rider and UUID pair protects concurrent retries. Credits are fixed at 50,000 paise. This demo permits overdrafts. There is no cash withdrawal, external transfer or real payment provider.

See the [Trips contract](../../contracts/openapi/trips.yaml), [Payments contract](../../contracts/openapi/payments.yaml) and [operator guide](../phase-seven.md).

## Recovery procedure

1. For a planned recovery point, quiesce writes and let queued events drain. Record the deployed revision and migration versions. Run the health and reconciliation commands. Preserve signing material separately.
2. Take a snapshot and run the restore drill. Only use trusted archives. The checksum detects accidental changes. It does not establish who created an archive.
3. For an actual incident, retain the source data and provision a new isolated PostgreSQL cluster using the role bootstrap in platform/postgres/init. Restore each database with pg_restore in a single transaction as the cluster administrator. The tested commands are in deploy/recovery.sh. The drill container is disposable.
4. Before cutover, verify role grants, confirm migration versions and reconcile completed trip IDs against Payments. Review unsent outbox entries and broker offsets. Replaying already published records requires the original event IDs. Redis location leases should be refreshed by drivers.
5. Run the application checks on the replacement stack and verify customer-facing totals. Keep the previous cluster available until validation finishes. No automated cutover or destructive in-place restore is included.

## Deployment boundaries

The local deployment remains on loopback. The HTTPS checks run with an invalid placeholder hostname. A separate TLS-serving environment may set RIDEMESH_HTTPS=1 and an explicit comma-separated ALLOWED_HOSTS. This enables secure cookies, HTTPS redirection and an initial one-hour HSTS policy. Do not enable the optional RIDEMESH_HSTS_PRELOAD=1 profile without domain-wide HTTPS readiness. It adds a one-year policy, subdomains and the preload directive. The check does not register a domain or install certificates.

Before external deployment, provision and test TLS, proxy scheme handling, restricted origins, secret rotation, access controls, encrypted off-host backups, restore objectives, monitoring and rate limits. Verify Flask, the gateway and frontend separately. Replace simulated financial and verification workflows before use with real customers.
