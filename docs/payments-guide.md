# RideMesh · Receipts and refunds

**Phase 3 · Local demo · 24 December 2026**

RideMesh settles completed trips with simulated money. No card or bank account is required. Sign in again if your session predates the Payments service.

1. Complete a trip in the driver window. In the rider window, open **Recent rides** and choose **Receipt** once the fare shows as paid.
2. Select **Download receipt** to save a text copy. Check the fare against the original quote and compare the driver share with **Earnings** in the driver window.

![Rider receipt showing the fare, driver share and platform fee](images/payment-receipt.png)

## Reverse the demo fare

Select **Refund demo fare**, then **Confirm refund**. The full fare is reversed once. The trip stays completed. The driver’s net earnings decrease by the original driver share. Download a fresh copy to keep the updated status.

---

# How settlement works

## Follow a fare

For a ₹165.72 trip the platform keeps ₹33.14 and the driver earns ₹132.58. RideMesh rounds the 20% fee to the nearest paisa and assigns the remainder to the driver. The ledger stores integer paise. Each row sums to zero.

| Operation | Rider | Driver | Platform |
| --- | ---: | ---: | ---: |
| Capture | −16,572 | +13,258 | +3,314 |
| Refund | +16,572 | −13,258 | −3,314 |

## Check a delayed payment

The worker reads completed rides from `trips.v1`. It retries after two and four seconds. If three attempts fail, open the receipt and select **Retry payment**. The same payment ID protects against duplicate charges if the gateway already succeeded. The trip view catches up when the next outcome arrives on `payments.v1`.

## API access

Use an Identity bearer token. Replace `{trip}` with the trip UUID. The server obtains the amount from the completed trip.

| Request | Result |
| --- | --- |
| GET /payments | Latest 100 records across both roles and lifetime driver totals |
| GET /payments/{trip} | Receipt for the rider or assigned driver |
| POST /payments/{trip}/retry | Rider requeues a failed fare |
| POST /payments/{trip}/refund | Rider reverses a captured fare in full |

## Reproduce the checks

Run `make rides-up` from the repository root. Run `make payments-check` to complete a local ride, replay completion twice and submit eight concurrent refunds. The verified result was one capture, one reversal and zero net earnings for the test driver.

Run `make payments-load` for the isolated PostgreSQL test. All 10,000 fares settled despite 500 initial declines, 500 simulated lost responses and 1,000 replays. After 500 refunds the journal still balanced. The 19.82-second run excludes HTTP and broker delivery.
