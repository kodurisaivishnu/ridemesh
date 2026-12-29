# RideMesh · Ride messages

**Phase 8 · First feature · 27 December 2026**

Once a driver accepts a solo ride, the rider and driver can exchange short messages from the trip screen. For example, let the driver know which entrance to use. Avoid sensitive details. Drivers should use the panel only when safely parked.

![Two-way pickup conversation](images/ride-chat.png)

## Try it locally

1. Run `make deploy-local` and open [RideMesh](http://127.0.0.1:8080/) in separate rider and driver browser sessions.
2. Request and accept a ride. Send a message of up to 500 characters. Check the other window and send a reply.
3. Cancel or complete the trip. The panel closes. A new driver gets a fresh conversation if the assignment changes. A shared-trip link never grants chat access.

## How it works

The app displays the latest 50 messages. WebSocket notifications prompt a refresh, with a six-second polling fallback. A retry with the same message key returns the original result. An old draft cannot be sent to a replacement driver.

Trips deletes message rows on reassignment, cancellation and completion. Database backups made during a trip can still contain the conversation. The local HTTP demo has no end-to-end encryption.

Run `make chat-check` for the local two-driver test. It creates synthetic accounts and a cancelled ride, checks access and duplicate requests, and verifies message cleanup.
