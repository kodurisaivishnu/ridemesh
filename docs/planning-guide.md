# RideMesh · Plan a ride

**Phase 5 · Rider guide · 24 December 2026**

Choose a pickup and destination. Open **Schedule, promo & saved places**. Leave the time blank to ride now, or choose a time in the next 30 days. The browser uses your local time.

![Booking options with the RIDE20 code and a saved Work landmark](images/planning.png)

## Save time and check the price

- Set **Saved Home** or **Saved Work** to one of five landmarks. Select **From here** or **To here** to use it. Choose **No saved place** to remove it.
- Enter **RIDE20** for 20% off, capped at ₹50. A ₹100 fare becomes ₹80. A ₹300 fare becomes ₹250. Check the displayed saving before you book. The code is reusable in this demo.
- Select **Schedule ride**. The fare locks now. Driver search starts at the chosen time and lasts up to five minutes. A driver is not reserved in advance. To change the time, cancel in **Recent rides** and book again.

---

# History and driver performance

## Export your rides

Under **Recent rides**, choose **Download all rides (CSV)**. The screen shows up to 50 recent requests. The file includes your complete rider history, newest first, including scheduled and cancelled requests.

The file contains trip IDs, booking and scheduled times in UTC, pickup and destination coordinates, status, promo, currency, fare in paise and payment status. Divide the fare by 100 for rupees. A cancelled ride can have a quoted fare without a charge. Keep this file private because it includes location history.

## Read the driver figures

Approved drivers see lifetime performance above their ride history. A scheduled trip counts once it is completed. Gross fares include the full discounted fare before fees or refunds. Use **Earnings** to see the actual simulated driver share after reversals.

| Example | Amount |
| --- | ---: |
| Original quote | ₹100 |
| Fare after RIDE20 | ₹80 |
| Driver share before a refund | ₹64 |
| Platform fee | ₹16 |
| Driver net after a full refund | ₹0 |

## Check dispatch and recovery

From the repository root, run `make rides-up` and then `make ride-health`. Any schedule, unpublished trip event or expired offer delayed by more than 60 seconds triggers a nonzero exit. Inspect `make logs s=dispatch` for matching and `make logs s=trip-relay` for event delivery.

After a delay, dispatch uses only the remaining portion of the original five minutes. If time runs out, the app shows **Search ended**. Cancel and request again.

- `make planning-check` creates local test accounts and verifies booking, cancellation, replay, fare, driver figures and private CSV export.
- `make schedule-recovery-check` simulates a delay and rolls back its test records. It checks the monitor and confirms that dispatch respects the original search window.
