# Deploying Malipo Insights (auth gateway + KG endpoint + dashboard)

This is the one-stop guide to stand the service up on a server for the team. It
brings up four containers with a single `docker compose` command:

| Container | What it is | Port |
|---|---|---|
| `db` | MariaDB 10.4, seeded with sample invoice data on first boot | internal only |
| `ontop` | Ontop **SPARQL endpoint** (virtual KG over the DB) | **localhost-only** |
| `gateway` | FastAPI **auth + SPARQL proxy** (login, JWT) — the only public way to the data | **8090** |
| `dashboard` | React + Cytoscape **KG dashboard**, served by nginx | **8088** |

**Auth is required.** Ontop is bound to `127.0.0.1` (not public) — all data access
goes through the gateway, which requires a logged-in user. The browser talks to the
**gateway (8090)** and the **dashboard (8088)**; both must be reachable by the team.
Port 8080 (Ontop) is **not** exposed to the internet. (For the full Oracle Cloud VM
walkthrough — account, VM shape, SSH — see
[`../docs/implementation-runbook.md`](../docs/implementation-runbook.md) Phase 1.)

---

## Prerequisites

- A Linux host (cloud VM) with **Docker Engine + Compose v2**.
- **Outbound internet at build time** — the build pulls base images, the MariaDB JDBC
  driver, and the gateway's Python packages.
- Ability to open inbound TCP **8088** (dashboard) and **8090** (gateway) to the team.

## Deploy — the whole stack

```bash
git clone <your-repo-url> malipo
cd malipo/deploy/ontop

cp ontop.properties.example ontop.properties   # bundled DB — no edits needed
cp .env.example .env                            # SET A REAL JWT_SECRET (see below)

docker compose up -d --build
```

`--build` builds the Ontop image (JDBC driver baked in), the gateway (FastAPI), and
the dashboard (Vite → nginx). First boot seeds the database. Give it ~30–60 s.

> **Why the two `cp` lines are required:** `ontop.properties` and `.env` are gitignored
> (they hold secrets), so they do **not** arrive via `git clone`. Copy them from the
> `.example` files.
>
> **⚠️ Edit `.env` before a real deploy:**
> - `JWT_SECRET` — set a long random string (e.g. `openssl rand -hex 32`). The default
>   is a placeholder; anyone who knows it can forge logins.
> - `ALLOW_OPEN_REGISTRATION` — `true` lets anyone self-register (fine for an early
>   team demo). Set `false` once your accounts exist to stop new sign-ups.

## Open the ports (two layers on a cloud VM — both required)

**(a) Cloud security list / firewall** — ingress rules for TCP **8088** and **8090**
(source `0.0.0.0/0`, or restrict to the team's IP range). Do **not** open 8080.

**(b) The instance's own firewall** — Oracle Ubuntu images block everything by default:
```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 8088 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 8090 -j ACCEPT
sudo netfilter-persistent save    # persist across reboot
```

## Verify

```bash
# Ontop is private — this runs on the server's localhost:
./smoke-test.sh http://localhost:8080/sparql       # expect seed rows
curl -s http://localhost:8090/health                # {"status":"ok",...}
```
Then from a browser open **http://<PUBLIC_IP>:8088** — you should see a **login
screen**. Register an account, sign in, and the force-directed graph + charts load
(fetched through the authenticated gateway).

**Done when** a registered user signs in and the dashboard shows live data.

---

## How the dashboard reaches the gateway (important)

The browser calls the gateway, so its URL must be reachable from each teammate's
machine — **not** `localhost`. Handled automatically:

- **Default (recommended): leave `DASHBOARD_API_ENDPOINT` blank in `.env`.** The app
  auto-detects the gateway as `http://<the-host-you-opened-the-page-on>:8090`. Opening
  `http://<PUBLIC_IP>:8088` "just works".
- **Override only if the gateway runs on a different host/port** — set
  `DASHBOARD_API_ENDPOINT=http://<gateway-host>:8090` and `docker compose up -d dashboard`.

## Multi-tenant data scoping (who sees which rows)

Logging in is not the whole story: a logged-in user should see **only their own
merchant's** data. That is enforced **server-side** — the dashboard calls `GET /graph`
and the gateway builds the (scoped) query itself, so a user cannot widen their view by
crafting their own SPARQL. (The raw `POST /sparql` passthrough still exists but is
**admin-only**, for debugging.)

How it works (`SCOPE_MODE` in `.env`):

- **`biller`** (default): each user is tied to one merchant by the merchant's **KRA PIN**,
  stored in that user's record. Users with no PIN assigned see nothing (fail-closed).
- **`tenant`**: same machinery against a dedicated tenant/org id — flip to this once the
  checkout data carries that field, and repoint `SCOPE_SUBJECT`/`SCOPE_PREDICATE`.
- **`none`**: single-tenant; every logged-in user sees all data.

**Admins** (`role = admin`) bypass scoping and see everything, and are the ones who
assign scopes. **The first account to register becomes an admin** — so register your
own account first on a fresh deployment.

Assign a user to their merchant (admin token required):
```bash
# list users to find the id
curl -s http://<IP>:8090/admin/users -H "Authorization: Bearer $ADMIN_TOKEN"
# attach user 2 to a merchant by KRA PIN (biller mode)
curl -s -X PATCH http://<IP>:8090/admin/users/2 \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H 'Content-Type: application/json' \
  -d '{"tenant_id":"P051234567A"}'          # or {"role":"admin"} to promote
```
The user must **log in again** for a scope/role change to take effect (it's carried in
their token). Setting `"tenant_id":""` clears the scope (user then sees nothing).

## Must stay plain HTTP, or go full HTTPS (the mixed-content trap)

If the dashboard is served over **HTTPS** but the gateway over **HTTP**, browsers block
the call as *mixed content* and the dashboard shows blank. Either keep both on plain
HTTP (`http://IP:8088` → `http://IP:8090`), or put **both** behind HTTPS (a reverse
proxy terminating TLS). Tokens travel in the clear on plain HTTP — fine for an internal
demo, but add TLS before real invoice data.

---

## Day-2 operations

```bash
git pull && docker compose up -d --build        # update to latest code
docker compose logs -f gateway                   # or: ontop, dashboard, db
docker compose restart                            # containers also restart on reboot
docker compose down                               # stop (keeps the DB volume)
docker compose down -v                            # stop AND wipe the DB (re-seeds next up)
```

**Lock down registration** once your team has accounts: set `ALLOW_OPEN_REGISTRATION=false`
in `.env`, then `docker compose up -d gateway`. Existing logins keep working; no new
sign-ups.

## Using the real production DB instead of the bundled one

Edit `ontop.properties` and point the `jdbc.*` values at the production MariaDB (same
`Clusters`/`ClusterItems`/`Checkouts` schema). You can then remove the `db` service.
The gateway also uses this DB for its own `app_users` table (a Python-owned table,
separate from the C#/EF tables).

## Low-memory host (e.g. 1 GB VM)

- Add swap + the memory overlay: see
  [`../docs/implementation-runbook.md`](../docs/implementation-runbook.md) §1.2b, then
  `docker compose -f docker-compose.yml -f docker-compose.micro.yml up -d --build`.
- The Vite (dashboard) and pip (gateway) builds are memory-heavy and may OOM on 1 GB.
  Build elsewhere or add swap before `--build`.

---

## Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Dashboard loads, but stuck on **login / "cannot reach gateway"** | The browser can't reach the gateway. Check port **8090** is open to the team; check you're not on HTTPS→HTTP (mixed content); `curl http://<IP>:8090/health` from your machine. |
| **Graph & charts empty after login** | Gateway can't reach Ontop. `docker compose logs gateway` (look for "Ontop unreachable"); confirm `ontop` is healthy. |
| **"No data scope assigned" / 403 after login** | Expected in `biller`/`tenant` mode until an admin assigns the user a scope — see *Multi-tenant data scoping*. (Admins and `SCOPE_MODE=none` are never scoped.) |
| **Register/login returns 422** | Invalid email format (e.g. reserved TLDs like `.test`/`.example` are rejected). Use a real domain. |
| **Register returns 403** | `ALLOW_OPEN_REGISTRATION=false`. Flip it in `.env` + `docker compose up -d gateway`, or have an admin create the account. |
| **Ontop exits / unhealthy** at startup | MariaDB isn't healthy yet. `docker compose logs db`. Ontop retries after the DB healthcheck passes. |
| **`smoke-test` empty bindings** | No seed rows. `docker compose down -v && docker compose up -d --build` re-runs the seed SQL. |
| **Build fails pulling images / `docker-credential-*` not found** | Build host has no outbound internet, or a local Docker-Desktop credential-helper issue (local Macs only — not a Linux VM concern). |
| **Port already in use** | Change `DASHBOARD_PORT` / `GATEWAY_PORT` / `ONTOP_PORT` in `.env`. |
