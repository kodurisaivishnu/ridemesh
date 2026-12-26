# Identity

Django and DRF provide password validation and account management at the platform layer. The first release supports riders. Accounts may submit vehicle details for staff review.

## Storage and API

Identity owns the identity database. A Django user has a UUID primary key, unique username and hashed password. POST /identity/register creates one rider. A duplicate username returns 409 even on concurrent requests. POST /identity/login checks credentials and returns a short-lived signed access token. No downstream calls or domain events are required.

## Failure handling

Clients can retry login after a lost response. They can renew an expired access token once per refresh credential. Trips verifies signatures locally using the public key. A database outage prevents new logins. Track response codes and latency separately for registration and login.

## Day 8 design

Store a digest of a random refresh credential with a seven-day absolute expiry. Serialize rotation with a row lock. Logout removes the refresh session. Existing access JWTs expire after 15 minutes. Driver applications belong to the authenticated account. Staff review vehicle details in the Identity admin. Trips checks the Identity driver endpoint with the user’s token before driver operations. Only APPROVED accounts can go online or advance rides.
