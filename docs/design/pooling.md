# Pooling and demand implementation

Trips migration 0011 introduces pool, peer and pool_guest. The primary booking owns dispatch. The second booking mirrors its lifecycle under a second row lock. Only the primary reserves a driver. The guest cannot accept or advance the ride. Pairing excludes both rider IDs from the candidate pool. The API exposes a paired indicator without the peer ID.

The worker selects up to 100 eligible requests with compatible partners per pass. It skips locked rows and compares pickup, destination and seat fare. It locks the primary before the guest when applying changes. A cancellation racing with pairing can return 409. Refresh before retrying. A replacement driver starts a fresh search window under the existing dispatch policy.

A separate completion event for each booking reaches Payments in the same way as a solo ride. Settlement, retries, support and refund access remain per seat. The sum across seats is the driver's gross fare before fees. Run `make pool-check` to verify category restrictions, account isolation, cancellation, replacement, duplicate completion and independent settlement. Test records persist locally.

## Forecast baseline

GET /trips/demand requires an approved driver token. The server counts requests at five exact public coordinates, using creation time. Let R be requests in the previous 30 minutes and P those in the preceding 30. The recent estimate is 0.75R + 0.25P. Historical windows cover the next half-hour shifted back by one to seven days. Days before the first stored booking are omitted.

With historical coverage the estimate is 55% recent and 45% historical mean. Five or more historical windows trigger removal of one high and one low value before computing the mean. Results round to one decimal. The model is a transparent baseline. It has not been validated against real-world demand or adjusted for synthetic accounts.

See the [user guide](../pooling.md), [API contract](../../contracts/openapi/trips.yaml) and [release workflow](../../deploy/README.md).
