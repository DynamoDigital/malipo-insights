# Ontop SPARQL Endpoint — Deployment (Module 0, part 1)

Stands up a live **virtual knowledge graph** over the MALIPO.GenAI MySQL/MariaDB
using [Ontop](https://ontop-vkg.org/). SPARQL queries are rewritten to SQL at
run time — no triples are copied. This is the prerequisite for every analytics
module (see [`../../docs/kg-modules-roadmap.md`](../../docs/kg-modules-roadmap.md)).

## What this serves

- **T-Box** (`ontology/malipo-insights.tbox.ttl`) — the schema.
- **Tier-3 virtual data** (`ontology/mappings/malipo-r2rml.ttl`) — `Clusters`,
  `ClusterItems`, `Checkouts` exposed live as `:Cluster` / `:LineItem` / `:Receipt`.

> Not yet served here: the Tier-2 **reference/SKOS** individuals
> (`malipo-insights.reference.abox.ttl`). These are a follow-up (load into a
> companion triplestore). Not needed for the part-1 smoke test.

## Two modes

| Mode | When to use |
|------|-------------|
| **Self-contained dev** (default) | You don't have an external DB. A MariaDB 10.4 container starts alongside Ontop, seeded with test data. Zero external dependencies. |
| **External DB** | The .NET app's real DB is reachable. Edit `ontop.properties` to point at it instead. |

## Prerequisites

1. **Docker** (with Compose v2).
2. A **JDBC driver jar** in `./jdbc/` — MariaDB Connector/J 3.5.3:
   ```bash
   mkdir -p jdbc
   curl -L --fail -o jdbc/mariadb-java-client-3.5.3.jar \
     "https://repo1.maven.org/maven2/org/mariadb/jdbc/mariadb-java-client/3.5.3/mariadb-java-client-3.5.3.jar"
   ```

## Setup (self-contained dev — default)

```bash
cd deploy/ontop
cp ontop.properties.example ontop.properties   # no edits needed for dev mode
cp .env.example .env
docker compose up -d
```

Compose starts MariaDB first (waits for its healthcheck), then Ontop.
The DB is seeded with 2 clusters, 2 checkouts, and 4 line items on first boot.

## Verify (definition of done)

1. Open the Ontop web UI: **http://localhost:8080** (or your `ONTOP_PORT`).
2. Or run the smoke test:
   ```bash
   ./smoke-test.sh
   ```
   It runs:
   ```sparql
   PREFIX : <http://example.org/ontology/malipo-insights#>
   SELECT ?item ?price ?clusterCode WHERE {
     ?item a :LineItem ; :hasUnitPrice ?price ;
           :assignedToCluster [ :hasClusterCode ?clusterCode ] .
   } LIMIT 20
   ```

**Done when** that query returns 4 rows (the seed items). That confirms the live
virtual KG works and unblocks Modules 1 & 3.

## Switching to the real external DB

Edit `ontop.properties` and swap the `jdbc.*` values to point at the production
MariaDB. The schema (`Clusters`, `ClusterItems`, `Checkouts`) is identical — the
.NET app uses the same EF Core migration.

## Troubleshooting

- **Ontop exits immediately** — MariaDB may not be healthy yet. Run
  `docker compose logs db` to see its startup progress.
- **`No suitable driver`** — the jar isn't in `./jdbc/`, or the filename doesn't
  match what `jdbc.driver` expects.
- **`results.bindings` is empty** — the endpoint is up but the DB has no
  `ClusterItems` rows. For the dev stack this shouldn't happen (seed data is
  loaded); if it does, run `docker compose down -v` to wipe the volume and
  `docker compose up -d` again so the init SQL re-runs.
- **Port conflict on 3306** — add `ports: ["3307:3306"]` under the `db` service
  if something else uses 3306. Ontop talks to `db:3306` internally so it is
  unaffected.

## What's next after this is green

- Module 0, part 2: unpack `CheckoutData` (JSON_TABLE view / Ontop lens) to
  surface merchant/biller/vehicle/VAT context.
- Then Modules 1 (Spend/Savings dashboard) and 3 (Cluster explorer).
