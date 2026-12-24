# Implementation Runbook — Hosting, Extraction, Dashboard, ML Loop

The sequenced, step-by-step build for the five workstreams. Companion docs:
[`kg-modules-roadmap.md`](kg-modules-roadmap.md),
[`kg-architecture-concepts.md`](kg-architecture-concepts.md),
[`ml-graph-approach.md`](ml-graph-approach.md),
[`ml-foundation-models-architecture.md`](ml-foundation-models-architecture.md).

**Status legend:** ✅ done · 🟡 in progress · ⬜ not started

| Phase | Workstream | Runs where | Status |
|---|---|---|---|
| 1 | Oracle Cloud VM — host current stack | Your cloud account + SSH | ⬜ |
| 2 | `CheckoutData` JSON extraction + tenancy | Repo (code) | ✅ |
| 3 | Visualization dashboard (KG + outputs) | Repo (code) | 🟡 |
| 4 | `ML_Anomalies` write-back loop | Repo (code) | ⬜ |
| 5 | PyKEEN recommendation pipeline | Repo (code) | ⬜ |

Dependency path:
```
Phase 1 (host) ──┬── Phase 3 basic charts (cluster/price — work on current endpoint)
                 ├── Phase 4 ML_Anomalies loop
                 └── Phase 2 JSON extraction ──┬── Phase 3 tenant/merchant views
                                               └── Phase 5 recommendation
```

---

## Phase 1 — Oracle Cloud Always Free VM (host it)

Goal: the exact `deploy/ontop` stack running on an always-on public IP the team can
bookmark. ~45 min.

### 1.1 Create the account
- Sign up at **oracle.com/cloud/free**. Needs email, phone, and a card for identity
  verification (**Always Free resources are never charged**).
- **Pick your home region carefully — it cannot be changed.** Choose the one nearest
  your team for latency.

### 1.2 Create the VM
- Console → **Compute → Instances → Create instance**.
- **Image:** Canonical Ubuntu 22.04 (or 24.04) LTS.
- **Shape:** change to **Ampere (ARM) → VM.Standard.A1.Flex**, set **2 OCPU / 12 GB**
  (inside the Always Free allowance; far more headroom than the x86 micro for
  JVM + MariaDB).
- **SSH keys:** "Save private key" — keep the `.key` file safe.
- Create. Note the **public IP** when it's running.

> **Arch check (do once):** Ontop is a Java image. Confirm it has an arm64 build:
> `docker manifest inspect ontop/ontop:5.5.0 | grep -i arch`.
> If only `amd64` appears, either (a) recreate the VM on the x86 **VM.Standard.E2.1.Micro**
> shape and add 2 GB swap, or (b) install qemu binfmt and run with `platform: linux/amd64`.
> MariaDB is multi-arch, so it's fine either way.

### 1.2b — x86 micro variant (use if A1.Flex is "out of capacity")

The ARM A1 free shape is chronically capacity-constrained. The x86
**VM.Standard.E2.1.Micro** (1 OCPU / 1 GB, Always Free) is almost always available
and its Ontop image is native amd64 (no arch check needed). The only catch is RAM —
handled by swap + the `docker-compose.micro.yml` overlay.

**Create it:** same as 1.2 but choose shape **VM.Standard.E2.1.Micro**.

**Add swap (absorbs the startup memory peak):**
```bash
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h      # confirm 4G swap
```

**Bring it up with the memory overlay** (instead of the §1.6 command):
```bash
docker compose -f docker-compose.yml -f docker-compose.micro.yml up -d
docker compose -f docker-compose.yml -f docker-compose.micro.yml logs -f ontop
```
The overlay sets `performance_schema=OFF` + a 64 M InnoDB pool on MariaDB and caps
the Ontop JVM at `-Xmx384m`. Startup is slower (swap) but steady-state fits. If Ontop
OOMs at boot, lower `-Xmx` to 320m in `docker-compose.micro.yml`; if it needs more,
448m.

### 1.3 Open the ports (two layers — the classic gotcha)
Both must be opened or the endpoint is unreachable:

**(a) Oracle security list** — VCN → your subnet → Security List → Add Ingress Rule:
- Source `0.0.0.0/0`, IP protocol TCP, destination port **8080**. (Port 22 is already open.)

**(b) The instance firewall** — Oracle Ubuntu images block everything by default:
```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 8080 -j ACCEPT
sudo netfilter-persistent save      # persist across reboot
```

### 1.4 SSH in and install Docker
```bash
chmod 400 ~/Downloads/your-key.key
ssh -i ~/Downloads/your-key.key ubuntu@<PUBLIC_IP>

# on the VM:
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker ubuntu && newgrp docker
```

### 1.5 Get the project onto the VM
The compose file mounts `../../ontology/*.ttl`, so **both** `ontology/` and
`deploy/ontop/` must be present in the same layout. Either:

**Option A — from your Mac (scp the two folders, preserving structure):**
```bash
# run locally, from the "Malipo Insights" folder
tar czf malipo.tgz ontology deploy
scp -i ~/Downloads/your-key.key malipo.tgz ubuntu@<PUBLIC_IP>:~
# on the VM:
mkdir -p ~/malipo && tar xzf ~/malipo.tgz -C ~/malipo
```
**Option B — `git clone`** if/when the repo is pushed to a remote.

### 1.6 Bring it up
The MariaDB JDBC driver is baked into the Ontop image at build (see
`deploy/ontop/Dockerfile`), so no manual jar download is needed.
```bash
cd ~/malipo/deploy/ontop
cp ontop.properties.example ontop.properties    # self-contained stack — no edits
cp .env.example .env                             # leave DASHBOARD_SPARQL_ENDPOINT blank → auto-detect
docker compose up -d --build                     # builds Ontop (+jar) and the dashboard
docker compose logs -f ontop                     # wait for "Started OntopEndpointApplication"
```

### 1.7 Verify + share
- Browse to **http://<PUBLIC_IP>:8080** — the Ontop SPARQL UI.
- `./smoke-test.sh http://<PUBLIC_IP>:8080/sparql` → 4 seed rows = **done**.
- Browse to **http://<PUBLIC_IP>:8088** — the KG dashboard (auto-detects the :8080
  endpoint from the host you opened it on; no config edit needed).
- Share both URLs with the team. (Open **8080 and 8088** in the security list +
  `iptables` per §1.3.)

> **Security (you chose "open for dev seed data").** Fine while it's seed data. Before
> real invoice data loads: restrict the 8080 ingress to the team's IP range, and put
> auth in front (reverse proxy or the planned FastAPI+JWT layer). Flagged, not done.

---

## Phase 2 — `CheckoutData` JSON extraction + tenancy

Goal: surface `:Merchant`/`:Biller`/`:Vehicle`/`:TaxDetail` (trapped in the
`Checkouts.CheckoutData` JSON blob) as queryable triples, and enable per-tenant
scoping. This is the hard prerequisite for tenant dashboards (Phase 3) and
recommendation (Phase 5).

### 2.1 Inspect a real blob first
The blob's exact field names must be confirmed against real data (seed data uses a
simplified shape). On the DB:
```sql
SELECT CheckoutData FROM Checkouts LIMIT 3;
```
Map the actual JSON paths to the T-Box's documented ones (`:dbSource` annotations):
`CheckoutData.biller`, `.merchant`, `.vehicle`, `.VAT`, per-item `vatId`.

### 2.2 Expose the JSON as columns (MySQL `JSON_TABLE` view)
Create a SQL **view** that flattens the blob into columns Ontop can map:
```sql
CREATE OR REPLACE VIEW v_checkout_parties AS
SELECT c.Id AS CheckoutId,
       jt.merchantName, jt.merchantId, jt.billerType,
       jt.vat, jt.vehicleReg, jt.vehicleMake
FROM Checkouts c,
JSON_TABLE(c.CheckoutData, '$'
  COLUMNS (
    merchantName VARCHAR(255) PATH '$.merchant',
    merchantId   VARCHAR(64)  PATH '$.merchantId',
    billerType   VARCHAR(64)  PATH '$.biller.billerType',
    vat          DECIMAL(12,2) PATH '$.VAT',
    vehicleReg   VARCHAR(64)  PATH '$.vehicle.registrationNumber',
    vehicleMake  VARCHAR(64)  PATH '$.vehicle.make'
  )) AS jt;
-- adjust PATHs to the shape found in 2.1
```

### 2.3 Extend the R2RML mapping
Add TriplesMaps over `v_checkout_parties` emitting `:Merchant`, `:Biller`,
`:Vehicle`, `:TaxDetail` individuals and linking them to the `:Receipt`
(`:hasBiller`, `:concernsVehicle`, `:hasTaxDetail`). Pattern mirrors the existing
maps in `ontology/mappings/malipo-r2rml.ttl`.

### 2.4 Tenancy
- Resolve a merchant → party IRI.
- Enforce a mandatory filter on every tenant query
  (`?doc :hasBiller <tenantIRI>`), or a named graph per tenant.
- Anonymize market benchmarks (correctness requirement — never leak another tenant's
  raw rows).

**Done when:** a SPARQL query returns receipts filtered to one merchant, with VAT and
vehicle context, over live data.

> **Status (done):** extraction is implemented via a `v_checkout_parties` view
> (`deploy/ontop/init-db/02_checkout_views.sql`, `JSON_EXTRACT`/`JSON_UNQUOTE` —
> MariaDB 10.4 has no `JSON_TABLE`) + R2RML maps emitting `:Biller`/`:Merchant`,
> `:Vehicle`, `:TaxDetail` and `:hasVAT`. Seed is an enriched nested Kenyan/eTIMS
> shape (tolerant view falls back to the old flat keys). The dashboard shows
> Merchant/Vehicle nodes and a merchant filter.
>
> **Server-side tenant enforcement: DONE.** A self-hosted FastAPI gateway
> (`deploy/gateway/`) fronts Ontop (now bound to localhost). The dashboard reads via
> `GET /graph`; the gateway *owns* the query and injects a mandatory scope filter
> (`?receipt :hasBiller ?p . ?p :hasTaxId "<user PIN>"`), so a user cannot read outside
> their scope — the client never sends SPARQL. Scope is configurable
> (`SCOPE_MODE=biller|tenant|none`, default `biller`; flip to `tenant` once a
> tenant/org field exists by repointing `SCOPE_SUBJECT`/`SCOPE_PREDICATE`). Admins
> bypass scoping and assign scopes via `PATCH /admin/users/{id}`; first registrant is
> admin. Raw `POST /sparql` is admin-only. See `deploy/README.md` → *Multi-tenant data
> scoping*. **Still open:** benchmark anonymization (k-anonymized cross-tenant price
> comparisons).

---

## Phase 3 — Visualization dashboard (KG + outputs)

Goal: a lightweight web dashboard the team opens in a browser. It queries the Ontop
SPARQL endpoint directly (CORS is already enabled: `ONTOP_CORS_ALLOWED_ORIGINS "*"`),
so **no backend is required** for read-only views. Lives in `deploy/dashboard/`.

> When building the charts, follow the **dataviz** skill (palette, chart-type choice,
> accessibility) before writing chart code.

### 3.1 Stack
- **Built:** React + Vite app in [`deploy/dashboard/`](../deploy/dashboard/), served by an
  nginx service added to the compose stack (`dashboard`, default host port **8088**).
- **Graph viz:** **Cytoscape.js** (`fcose` force layout) — the force-directed explorer
  matching the sample screenshots: `weight ≥` slider, Expand All / Reset, search box,
  type-color legend, and a right-hand detail panel on node click.
- **Charts:** **Recharts** — spend-by-cluster, price band per item, spend trend.
- Browser calls the SPARQL endpoint directly (CORS `*`); no backend. The endpoint URL
  is injected at container start from `DASHBOARD_SPARQL_ENDPOINT` (see `.env.example`),
  so local vs VM is a one-line env change, no rebuild.

### 3.2 Views (map to roadmap modules)
| Panel | Source module | Query shape |
|---|---|---|
| **Spend by cluster** (bar) | Module 1 | group `:LineItem` `:hasUnitPrice` by `:assignedToCluster`/`:hasClusterCode` |
| **Price band per item** (min/avg/max) | Module 1 | cluster `AVG`/`MIN`/`MAX` vs the item's price |
| **Spend trend** (line) | Module 1 | `:hasCheckoutDate` time bucketing |
| **Cluster explorer** (hub-spoke graph) | Module 3 | `:Cluster` + member `:LineItem`s, 1001 anomalies flagged |
| **Supplier comparison** (bipartite graph) | Module 2 | item↔`:Merchant` edges weighted by price (needs Phase 2) |
| **Outputs panel** | Phase 4/5 | list `:Anomaly` (1001/1002) and `:Recommendation`/`:recommendsMerchant` |

### 3.3 Steps
- [x] `deploy/dashboard/` React+Vite scaffold + runtime endpoint config (`config.js` via
      `SPARQL_ENDPOINT` env at container start).
- [x] SPARQL client helper (`src/sparql.js`, POST + flatten bindings → JS objects).
- [x] Spend-by-cluster bar + price band (Recharts) — works on the **current** endpoint.
- [x] Spend trend line — current endpoint.
- [x] Cluster/Receipt/LineItem node-link explorer (Cytoscape `fcose`) + detail panel.
- [x] Served via the `dashboard` nginx service in `deploy/ontop/docker-compose.yml`.
- [ ] Supplier bipartite graph (Module 2) — after Phase 2 (`:Merchant` nodes).
- [ ] Outputs panel reading `:Anomaly` / `:Recommendation` — after Phase 4/5.

**Run it locally:** `cd deploy/ontop && docker compose up -d --build` → open
**http://localhost:8088** (SPARQL UI stays at :8080). For dev with hot reload:
`cd deploy/dashboard && npm install && npm run dev`.

**On the VM:** set `DASHBOARD_SPARQL_ENDPOINT=http://<PUBLIC_IP>:8080/sparql` in `.env`,
open the dashboard port (e.g. 8088) in BOTH the Oracle security list and the instance
`iptables` (same two-layer gotcha as §1.3), then `docker compose up -d --build`. Share
**http://<PUBLIC_IP>:8088**.

> **x86 micro (1 GB):** the Vite build is memory-heavy and may OOM on the micro VM.
> Build `dist/` on your Mac (or the A1), or add swap (§1.2b) before `--build`.

**Done when:** opening the dashboard shows live cluster spend, a price band per item,
a cluster graph, and (as later phases land) the ML outputs — all from the endpoint.

---

## Phase 4 — `ML_Anomalies` write-back loop

Goal: demonstrate closing the loop — Python computes anomalies, writes them to a
Python-owned table, and R2RML re-exposes them as `:Anomaly` individuals. See
[`kg-architecture-concepts.md`](kg-architecture-concepts.md) §3.

### 4.1 Python-owned table (NOT a C#/EF table)
```sql
CREATE TABLE ML_Anomalies (
  Id            char(36)    NOT NULL PRIMARY KEY,
  ClusterItemCode int       NOT NULL,          -- links to ClusterItems
  AnomalyCode   varchar(8)  NOT NULL,          -- '1001' | '1002'
  Description   varchar(255) NOT NULL,
  Score         double      NOT NULL,
  DetectedAt    datetime(6) NOT NULL,
  KEY IX_ML_Anomalies_Item (ClusterItemCode)
);
```

### 4.2 Python detector (reads via SPARQL, writes via SQL)
A script that runs the Phase-0 IQR query (SPARQL → DataFrame), computes 1001 price
outliers, and `INSERT`s rows into `ML_Anomalies`. Scheduled (cron) or on-demand.
Writes go straight to MariaDB — **never through Ontop** (read-only).

### 4.3 R2RML block → `:Anomaly`
Add a TriplesMap over `ML_Anomalies` emitting `:Anomaly` individuals
(`:hasAnomalyCode`, `:hasAnomalyDescription`) and linking the `:LineItem`
via `:hasAnomaly` (join on `ClusterItemCode`).

**Done when:** a SPARQL query returns the ML-detected anomalies as `:Anomaly`
individuals attached to their line items — insight is now queryable graph data.

---

## Phase 5 — Recommendation pipeline (SPARQL dump → PyKEEN → write back)

Goal: predictive merchant recommendation as link prediction. See
[`ml-graph-approach.md`](ml-graph-approach.md). Needs Phase 2 (merchant edges) + real
history.

### 5.1 Export a training snapshot
SPARQL `SELECT`/`CONSTRUCT` dump → `(head, relation, tail)` TSV, e.g.
`(receipt, hasBiller, merchant)`, `(receipt, hasLineItem, item)`,
`(item, assignedToCluster, cluster)`.

### 5.2 Train
```python
from pykeen.pipeline import pipeline
from pykeen.triples import TriplesFactory
tf = TriplesFactory.from_path("malipo_triples.tsv")
train, test = tf.split([0.9, 0.1])
result = pipeline(training=train, testing=test, model="RotatE",
                  training_kwargs=dict(num_epochs=200))
```

### 5.3 Score + rank
For a customer node, score `(customer, buysFrom, ?merchant)`, take top-N.

### 5.4 Write back
`INSERT` ranked recommendations into an `ML_Recommendations` table; R2RML exposes
them as `:Recommendation` + `:recommendsMerchant` (term 2002). The dashboard's
Outputs panel (Phase 3) then renders them.

**Done when:** top-N supplier recommendations beat the price-only baseline (Module 2)
on held-out purchases, and appear in the KG + dashboard.

---

## Guardrails (carry through all phases)
- Ontop is **read-only** — all writes via MariaDB (C#/EF for system-of-record;
  Python-owned tables for derived ML).
- **Tenant isolation + benchmark anonymization** is a correctness requirement.
- Restrict the public endpoint + add auth **before** real invoice data lands.
