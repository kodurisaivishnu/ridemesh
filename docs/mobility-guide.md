# RideMesh · Routes and sharing

**Phase 6 · Rider guide · 24 December 2026**

Choose two landmarks and select **Standard** or **XL**. XL costs 1.4 times the Standard tariff at the same demand level. Promotions apply afterward. Each class has its own available drivers and demand multiplier.

The map shows estimated driving time. Once the trip starts, the arrival clock adds this duration to the recorded start time. Traffic and changes of route do not update the estimate.

![Shared trip with route and driver position](images/shared-trip.png)

## Share an active trip

In **Recent rides**, open **Share this trip** after a driver accepts. Choose **Create private link** and copy it into a separate browser window on this computer. Anyone with the link can see both stops and the driver's position. **Stop sharing** revokes access. Links also end after 30 minutes, replacement, reassignment, cancellation or completion.

**Emergency assistance** opens the phone dialer for [India's 112 service](https://www.mha.gov.in/sites/default/files/AREnglish_24032026.pdf#page=301) on supported devices. Use it only for a real emergency. RideMesh sends no alert or location to responders.

---

# Driver review and staff reports

## Apply with demo references

Open **Drive with RideMesh** and choose a vehicle class. Enter synthetic details only. Each demo document reference needs the prefix shown and four to twelve uppercase letters or digits after it.

| Field | Example |
| --- | --- |
| Vehicle class | XL |
| Vehicle model | Demo van |
| Registration plate | DEMO 123 |
| Demo licence reference | DEMO-DL-1234 |
| Demo registration reference | DEMO-RC-1234 |

Submit once. The application stays pending until staff review it. Use **Check status** to refresh. The demo checks the reference formats and records a staff decision. It does not authenticate real documents or consult government registries.

## Review an application

1. Run `make identity-admin` if you need a local staff account.
2. Open [Identity admin](http://127.0.0.1:8080/identity/admin/) and select **Driver applications**. Find the record by username or plate.
3. Review the two demo references and vehicle category. Mark both checks before approving. Staff can also reject an application.
4. For a quick test, `make demo-driver CATEGORY=XL` creates a preapproved synthetic XL driver. The default class is Standard.

## Read the dashboard

Run `make trips-admin` to create separate credentials if needed. Open [Trips admin](http://127.0.0.1:8080/trips/admin/trips/trip/). Filter by class, booking date, ride status or payment status. The summary follows the current filters.

Completion is completed rides divided by all requests in the selection. Gross fares count completed trips before refunds and platform fees. Compare the refund count with the payment audit before interpreting gross fares as revenue.

---

# Local deployment and load tests

## Run the built app

With Docker Compose, uv and Node.js installed, run the following from the repository root.

```bash
make deploy-local
```

Open [RideMesh on port 8080](http://127.0.0.1:8080/). This command runs tests, installs locked browser dependencies, builds the app and backend images, migrates databases and starts the local stack. It checks the dispatch queues and the web entry point. A custom TRAEFIK_PORT changes the address printed by the command.

Use `make ps` for container health. Use `make down` to stop the project while retaining named volumes. This deployment stays on loopback. Shared links work only on the same machine.

## Reproduce the checks

| Command | Scope |
| --- | --- |
| make admin-check | Approval gate and filtered reports in rolled-back transactions |
| make mobility-check | Category selection, quotes and link lifecycle with test accounts |
| make quote-load | One synthetic rider, 80 requests at each concurrency level |
| make reconcile | Compare mock gateway records and ledger entries |

## Measured quote performance

| Concurrent clients | Quotes per second | p95 latency |
| --- | ---: | ---: |
| 1 | 51.3 | 32.5 ms |
| 4 | 148.2 | 42.8 ms |
| 12 | 167.3 | 96.8 ms |

All 240 requests succeeded in this short local run. It measured cached road quotes through the gateway. It excludes dispatch, settlement and live routing.

Route data comes from [OSRM](https://project-osrm.org/) and [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. The snapshot covers all 20 directed routes among the five landmarks. Other points use straight-line distance without an arrival estimate.
