# Phase 6 implementation notes

## Road data and fares

The [snapshot](../../services/trips/src/trips/roads.json) was collected on 24 December 2026 for the five public demo landmarks. Each ordered pair was queried once using the [OSRM Route service](https://project-osrm.org/docs/v5.24.0/api/) at router.project-osrm.org with the driving profile, simplified overview and GeoJSON geometry. Each record stores whole metres, whole seconds and longitude/latitude pairs. Road data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Routing by OSRM. The bundled route data is available under the same database license.

The server reads the snapshot locally. Live GPS samples never go to OSRM. Optional browser tiles send map-area requests to OpenStreetMap. Endpoints can snap to adjacent roads, particularly near the lake. Geometry is a preview. There is no live traffic, turn-by-turn navigation or prediction of the driver's pickup time.

Quotes bind the class, rider, route, promo and time. Apply demand within the category, multiply XL by 1.4 with rounding to paise, then subtract the promotion. The Identity service supplies the approved class for Redis positions. Dispatch filters candidates by category and rechecks it under the trip lock. Existing drivers and trips default to STANDARD. Previously approved drivers keep their access. Older pending applicants without references can submit the new form.

## Sharing and privacy

The rider issues a signed, random, per-trip link through POST /trips/{trip_id}/share. The browser keeps the token in the URL fragment and sends it in the body of POST /trips/shared. Anyone holding it can view the two stops, status, route, and latest driver coordinates with their sample time. The viewer polls every four seconds. A link can be copied or recorded by a viewer. Revocation prevents further reads.

Only active assignments are visible. A replacement invalidates the previous token. POST /trips/{trip_id}/revoke clears the key. Reassignment also clears it. Signed tokens expire after 1,800 seconds. Missing or expired driver samples produce an empty position. The viewer receives no account details, receipts or support messages. The local static server and HTTP gateway are for this computer only.

## Interfaces

- [Identity API](../../contracts/openapi/identity.yaml) requires two synthetic references for new applications. No identity files are collected. Admin checks use model validation.
- [Trips API](../../contracts/openapi/trips.yaml) describes the new routes and sharing scope. Trip admin aggregates the filtered query across all matching pages.
- [Operator guide](../mobility-guide.md) covers deployment and load measurements. The staff checks roll back changes. The live integration and load tests create persistent synthetic records.
