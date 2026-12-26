# Payments and settlement

## Scope and assumptions

RideMesh uses a local mock gateway only. No card data, bank credentials or external transfers enter this flow. Payments runs as a Flask API and a worker using SQLAlchemy, PostgreSQL and Alembic. It owns the payments database. The demo allocates 80% to the driver and 20% to the platform, rounding the fee to the nearest paisa and assigning the remainder to the driver. A rider can reverse a captured demo fare once, in full.

## Completion and retries

1. Trips publishes trip.completed with trip, rider and driver IDs and the final INR fare. Payments consumes trips.v1 and stores a pending payment before committing its consumer offset. A unique trip ID prevents a second charge even if a replay has another event ID.
2. The worker locks a due payment and submits a stable payment ID to the mock gateway. A timeout can occur after gateway success. Reusing the same operation ID returns the recorded result.
3. A capture writes a balanced journal, state and outgoing event together. Failed attempts leave no journal. Retry transient failures with a bounded delay, then let the rider retry explicitly. Trip completion remains independent of settlement.
4. A full refund reverses the original entries. Never edit posted amounts. Publish payment outcomes to payments.v1 and refresh both participants' views.

## Ownership and access

The rider and assigned driver can see a receipt. Only its rider may request a retry or full demo refund. Earnings derive from the requesting driver's journal entries, including reversals. All amounts use integer paise. Neither the browser nor a retry supplies an amount.

## Verification plan

Check duplicate completion events, concurrent refunds, cross-account authorization, decline recovery, timeout after capture, journal balance, and receipt updates in both browser sessions. Use isolated data to exercise 10,000 settlements with 10% first-attempt failures.
