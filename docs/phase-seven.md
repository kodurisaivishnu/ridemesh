# RideMesh · Stops and wallet

**Phase 7 · Rider and driver guide · 27 December 2026**

## Plan a multi-stop ride

1. Choose a pickup, select **+ Add stop** once or twice, and pick a final destination. Use a different landmark for every point.
2. Review the order, estimated driving time and fare. The quote includes all legs. It excludes waiting time at stops. Remove a stop before booking to change the route.
3. After pickup, the driver chooses **Start trip** and confirms each stop in order. The rider sees progress in **Recent rides**. The driver can complete the ride after the last stop.

## Follow the money

Open **Demo wallet** below the map. Select **Add ₹500 demo credit**. A completed fare reduces the balance. A full refund restores it. The balance includes all historical fare entries. The list shows the latest 100 movements.

![A demo credit followed by a ride fare](images/wallet.png)

The example shows ₹500 of credit and a ₹703.94 fare, leaving a ₹203.94 deficit. The demo permits negative balances and never collects real money.

---

# Bonuses and review flags

## Calculate the driver's share

Each confirmed intermediate stop transfers ₹10 of the platform fee to the driver, up to the full fee. The base fee is 20% of the discounted fare rounded to the nearest paisa. The rider pays the quoted amount.

| Ride | Driver share | Included bonus | Platform |
| --- | ---: | ---: | ---: |
| ₹200 direct | ₹160 | ₹0 | ₹40 |
| ₹200 with one stop | ₹170 | ₹10 | ₹30 |
| ₹200 with two stops | ₹180 | ₹20 | ₹20 |
| ₹60 with two stops | ₹60 | ₹12 | ₹0 |

The receipt shows the original split. **Driver earnings** includes the bonus once. A full refund reverses the entire credit to the driver, including the bonus. A stop confirmation records what the driver reported. The demo does not verify physical arrival.

## Review unusual bookings

Open **Trips** in [Trips admin](http://127.0.0.1:8080/trips/admin/trips/trip/). Filter by **Risk reason** and choose unreviewed records. The first matching rule is recorded at booking.

- A discounted fare of ₹1,000 or more.
- At least five requests by the same rider in two minutes, including the current request.
- At least three already refunded rides booked by that rider in the past 24 hours.

These signals can flag legitimate activity. Check the trip and payment records before drawing conclusions. Staff with trip change permission can select **Mark selected risk flags reviewed**. The action records an admin log entry. No automatic penalty, refund or booking block follows.

## Reproduce the checks

Run `make phase-seven-check` on the local stack. It tests six concurrent credit requests using one key, an altered quote, a flagged booking, stop order, wallet privacy and a refund. It leaves synthetic records. Run `make admin-check` to test review permissions with temporary staff accounts.

---

# Backups and release checks

## Protect local data

Run `make backup` to write separate Identity, Trips and Payments PostgreSQL dumps and checksums to a private folder under `.backups/`. These archives contain sensitive account and location data. They are excluded from Git and are unencrypted. Keep access restricted.

Run `make backup-loop` in a dedicated terminal for an immediate snapshot and another every 24 hours while the process runs. Stop with Ctrl+C. No schedule is installed. The loop exits on failure. Monitor storage and manage retention separately.

## Rehearse recovery

Run `make restore-check` to take a fresh snapshot and restore it into a temporary, network-isolated PostgreSQL container. To test an existing snapshot, use its directory from the backup output.

```bash
make restore-check ARCHIVE=.backups/your-snapshot-directory
```

The drill checks the archive hashes, restores the schema and tables, queries each database with its application role and checks journal balance. It discards the temporary container on exit. The active databases stay untouched.

The dumps are independent snapshots. They exclude Kafka, Redis, signing keys, environment files and externally stored assets. A full recovery requires the matching application version, separate secret recovery and reconciliation of trip completions with settlement.

## Check a release

| Command | Purpose |
| --- | --- |
| make deploy-local | Build and start the loopback demo |
| make release-check | Check dependencies, tests, migrations, dispatch, settlement and restore |
| make production-check | Report Django deployment warnings on the running services |
| make https-config-check | Check strict HTTPS settings in separate processes using a placeholder hostname |

The local gateway uses HTTP. The running services fail the strict production check by design. A separate settings check cannot establish that a real domain, certificate or proxy works.
