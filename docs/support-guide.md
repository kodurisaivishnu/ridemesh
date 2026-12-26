# RideMesh · Ratings and support

**Phase 4 · Rider and staff guide · 24 December 2026**

## After a ride

Open **Recent rides** and find a completed trip. Choose **Rate this ride**, select one to five stars and optionally add a comment of up to 500 characters. Check it before submitting. The rating is final and visible to you and authorized staff.

Use **Get help with this ride** for a fare dispute, a lost item or feedback on the ride. Describe the issue in up to 1,000 characters. Leave out sensitive details. You can open one case per completed ride.

![A five-star review and a resolved fare dispute](images/support-reply.png)

## Find the response

The app shows a dismissible banner when ride status changes or support replies during your session. Open **Support · Resolved** for the full response. After signing back in, you can still read the reply in the latest 50 rides. The demo sends no email, SMS or device notifications.

## Resolve a case as staff

Run `make trips-admin` once if you need a local administrator. In Trips admin at **http://localhost:8080/trips/admin/**, open **Support cases**. Filter by topic or resolution and search by trip or rider ID. The dashboard counts all open and resolved cases. Staff with review access also see the average rating across all reviewed rides.

Open a case, enter a reply and save. A nonempty reply closes the case. A reply does not move money. The rider can reverse a captured mock fare separately from the receipt.

---

# Payment reconciliation

## Check the local records

Start the stack with `make rides-up`. Run `make reconcile` from the repository root. The audit compares mock gateway receipts with payment status and the rider, driver and platform entries. It prints payment IDs for any discrepancies and exits with a nonzero status if any remain.

A payment awaiting its first charge or a declined payment with no gateway receipt and no journal entry is consistent. If a worker is actively processing a payment, give it time to finish and run the audit again.

| Finding | What to do |
| --- | --- |
| CAPTURE | The gateway recorded the correct fare. The local capture is missing. Check the ID and recover it. |
| REFUND | The original capture matches and the gateway recorded a full reversal. Recover the missing refund. |
| INVESTIGATE | Amounts, status or journal entries disagree. Inspect the records before taking action. |
| ORPHAN | A gateway receipt has no matching payment. Trace the original trip and payment ID. |

## Recover one confirmed operation

Use the payment UUID from the report. Replace the placeholder before running the command.

```bash
make reconcile RECOVER=payment-uuid
```

Recovery locks the payment and rechecks the evidence. For a confirmed gap it posts the missing journal entry and queues the outcome in one transaction. It never calls the gateway. Repeating recovery on a consistent payment leaves it unchanged. Investigations and orphan receipts require separate review.

## Verify the workflow

- `make reconcile-check` uses temporary PostgreSQL tables. It rolls back a capture and a refund after recording the gateway result, recovers each twice and checks for duplicate entries. It also tests conflicting amounts and missing payments.
- `make care-check` creates synthetic accounts, a ride, a review and an open case on the local stack. It checks access, validation, repeated submissions and history. The test records persist.
