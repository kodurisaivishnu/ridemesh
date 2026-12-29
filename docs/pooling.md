# RideMesh · Pool a ride

**Phase 8 · Rider and driver guide · 27 December 2026**

## Try a shared journey

1. Open [RideMesh](http://127.0.0.1:8080/) in three isolated browser sessions. Use two different rider accounts and one approved Standard driver.
2. Both riders choose **Charminar** to **HITEC City** and check **Pool with one rider**. Use an immediate Standard ride with no intermediate stops or promo code.
3. Check the fare per seat and request both rides. The accounts must choose the same pickup and destination in the same order. One rider cannot claim both seats.
4. The driver goes online near Charminar and accepts one offer for two riders. The offer shows the combined fare. Both riders see the driver on their maps.
5. Complete the ride. Each rider gets a separate receipt and wallet charge. A full refund reverses only that seat. Driver performance counts bookings, so one shared journey counts as two completed bookings.

## What each person pays

Each seat costs half the base Standard fare, rounded up to a whole paisa. Demand pricing does not apply. A ₹200 base fare costs each rider ₹100. An odd number of paise can add one paisa to the combined total.

The first booking starts a five-minute search window. The app waits for another eligible rider before requesting a driver. If the search expires, cancel and book again. There is no automatic switch to a full-price solo ride.

## Cancellation and privacy

Before the trip starts, either rider can cancel the pair. Both bookings close without charges. Once the driver starts the ride neither rider can cancel. Driver replacement keeps the seats together. The two riders have distinct trip IDs and cannot read each other's receipts. In-app messaging is available on solo rides only.

---

# Pickup demand and forecasting

Sign in as an approved driver. Open **Pickup demand & forecast** and select the last or next 30 minutes. The map refreshes once a minute while open. Larger circles indicate more requests. The table gives exact counts and forecast values for all five landmarks.

![Driver demand map and thirty-minute forecast](images/demand.png)

## Read the estimate

The estimate combines recent activity with the same half-hour on up to seven previous days. With little history the recent windows have more influence. A forecast of 0.8 means an estimated average of 0.8 requests. It is not a probability of finding a rider.

Counts include cancellations, each pooled seat and simulated test bookings. Scheduled rides count at booking time. The report excludes off-landmark coordinates. It does not change fares, assign drivers or guarantee demand.
