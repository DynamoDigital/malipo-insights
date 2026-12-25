# Malipo auth integration — notes

How the gateway (`deploy/gateway`) integrates with the Malipo auth API, and where
the live API differs from `Malipo_Authentication.pdf`.

## Architecture
- `AUTH_MODE=malipo`: Malipo is the identity provider. The gateway proxies
  registration (2-step OTP), login and refresh to Malipo.
- The gateway can't introspect Malipo user tokens (no endpoint in the spec), so
  after a successful login it mints its **own** short-lived session JWT and that is
  what the dashboard sends to `/graph` and `/sparql`.
- `app_users` is a **local profile** keyed by email, holding the user's **tenant**
  (data scope) and **role**. Gateway admins come from `ADMIN_EMAILS` (the Dynamo
  system admins), never from signup order.

## Verified contract vs the PDF
Tested live against `https://api.dev.malipo.org`:

| Step | PDF says | Actually works |
|---|---|---|
| Client token | `POST /auth/oauth/token?grant_type=client_credentials`, Basic auth | ✅ as documented |
| **User login** | `POST /auth/oauth/authorize`, Bearer client token, JSON `{grantType,username,password}` | ❌ returns `OAuth 2.0 Parameter: client_id`. **Use `POST /auth/oauth/token`** with **Basic client auth** + form `grant_type=password&username&password` (standard OAuth2 password grant). A bad user then returns `401 Bad credentials`. |
| **Token refresh** | `POST /auth/oauth/authorize`, `grantType=refresh_token` | ❌ same. **Use `POST /auth/oauth/token`** with Basic auth + form `grant_type=refresh_token&refresh_token=…`. |
| Register request / validate / resend | `POST /auth/v1/users/register/*`, Bearer client token | Implemented as documented — **not yet validated** end-to-end (would send a real OTP). Confirm on first real signup; may need the same correction. |

## Config (env; never commit real values)
`MALIPO_BASE_URL`, `MALIPO_CLIENT_ID`, `MALIPO_CLIENT_SECRET` (from `secrets.json`,
gitignored), `ADMIN_EMAILS`, `AUTH_MODE=malipo`.

## Still open
- First real signup must confirm the register/validate/resend contract.
- `app_users.tenant_id` is assigned by an admin; Malipo's login/token responses carry
  no tenant, so an admin maps each user to a tenant via `PATCH /admin/users/{id}`.
