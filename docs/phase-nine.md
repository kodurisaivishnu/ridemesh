# RideMesh · Weekly reservations

**Phase 9 · 27 December 2026**

## Choose a route on the map

1. Sign in at [RideMesh](http://127.0.0.1:8080/). In the pickup preview, select **Set pickup on map**. Choose the dot for Hussain Sagar.
2. Select **Set destination on map** and choose Gachibowli. Check the route, fare and distance. The dropdowns offer the same five landmarks and work with a keyboard.
3. Open **Schedule, promo & saved places**. Choose a local start time two days from now. Set **Weekly rides** to three and review the total before booking.

The scheduled time starts a driver search. Availability depends on who is online then. Book up to four rides at seven-day intervals. Every start must be within the next 30 days. RideMesh stores UTC timestamps, so the local hour can shift across a daylight saving change. Pooling requires an immediate ride.

## Manage upcoming rides

Open **Upcoming reservations** below the map. Each entry shows its date, route, fare and week number. Choose **Cancel this ride** to skip one week. **Cancel remaining series** asks for confirmation and removes every still-scheduled start in that series. Rides already searching or underway keep their current status. Check recent rides for individual cancellation options.

## Check your rewards

Open **Demo wallet**. Each captured fare earns ₹5 in mock cashback, including each paid pool seat. A refund removes that reward. Historical captures and refunds count too. With ₹500 in demo credit, a ₹120 fare leaves ₹385 after cashback. A full refund brings the balance back to ₹500.

---

# RideMesh · Operations

**Dispatch, payments and verification**

## How offers are ranked

Eligible drivers must meet the existing category, location freshness and 1.5 km radius checks. Each completed journey matched in the last hour adds 75 metres to the driver's ranking distance, capped at 300 metres. A pooled journey counts once. The physical radius stays fixed.

For example, a driver 100 metres away with two recent journeys ranks behind a driver 180 metres away with none. The offer still checks availability, previous exclusions and rider identity. This rule uses distance and workload without estimating traffic.

## Read the trip dashboard

Open Trips admin and select Trips. The current filters apply to scheduled bookings, active searches, pending offers, timed-out requests and mean time to match. The mean uses rows with a match timestamp and starts at the scheduled time or booking time. Counts represent bookings, including both seats of a pool.

## Verify the release

| Local check | What it exercises |
| --- | --- |
| make deploy-local | Unit tests, app build, migrations and health |
| make phase-nine-check | Weekly dates, pricing, retries and ownership |
| make phase-seven-check | Cashback, refund, wallet isolation and driver bonus |
| make admin-check | Filtered analytics and staff permissions |
| make reconcile | Fare journal discrepancies |

The integration checks create synthetic accounts and trip history. Use the local demo stack. The separate AWS preview template requires a prepared image and private network. See deploy/README.md for setup, verification and cleanup. No AWS launch was performed.
