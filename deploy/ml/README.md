# Malipo Insights — ML loop (item clustering + price anomalies)

A one-shot batch job that groups `checkout_items` into **clusters** by the
similarity of the item name, derives a **reference price** per cluster, and
flags per-item **price anomalies**. Results are written back to MariaDB, where
Ontop already maps them into the knowledge graph:

| Table           | Graph (R2RML → T-Box)                                        |
|-----------------|-------------------------------------------------------------|
| `clusters`      | `:Cluster` + `rdfs:label`, `:hasAveragePrice`, `:isActive`  |
| `item_clusters` | `:LineItem :assignedToCluster :Cluster`                     |
| `anomalies`     | `:LineItem :hasAnomaly :Anomaly` + code/description         |

The job **owns** these three tables and rebuilds them on every run (idempotent).

## Method

1. **Normalize** the name — lowercase; strip punctuation, standalone numbers and
   month tokens — so `"Loan repayment for Jan 2024"` and `"LOAN REPAYMENT"`
   collapse to one canonical string.
2. **Cluster the distinct normalized names** (a few hundred, not thousands) with
   TF-IDF features — word 1–2 grams ∪ char 3–5 grams — and **agglomerative
   clustering** (cosine distance, average linkage, a *distance threshold* so the
   number of clusters is discovered from the data, not fixed up front). This
   merges morphological variants (`loan repayment` / `loan payment` /
   `loan monthly installment`) with **no model download**.
3. Every item inherits its name's cluster.
4. Per cluster: item count, mean & median unit price, and **IQR price fences**.
5. An item is a **price anomaly** (code `1001`) when its unit price falls
   outside its cluster's IQR fences, in a cluster large enough to trust.

### Embeddings — a noted fallback, not the default

TF-IDF groups by **spelling**, so it will not merge names that mean the same
thing but are written differently (e.g. `donation` vs `contribution`). That is
usually the right behaviour for a price-reference tool. **If** evaluation shows
it over-splits semantically, swap `vectorize()` in `cluster_items.py` for
sentence-embeddings (e.g. `sentence-transformers` `all-MiniLM-L6-v2`, already
listed-but-commented in `requirements.txt`) feeding the **same** agglomerative
step — normalization, stats, anomaly flags and write-back are unchanged.

## Run it

The job connects to the `db` service on the compose network. From `deploy/ontop`:

```bash
# Build + run the one-shot job against the running stack:
docker compose --profile ml run --rm ml
```

Or standalone (any host that can reach the DB):

```bash
pip install -r requirements.txt
DB_HOST=127.0.0.1 DB_PORT=3306 DB_USER=ontop DB_PASSWORD=ontoppass DB_NAME=malipo \
  python cluster_items.py
```

### Tunables (env)

| Env                          | Default | Meaning                                              |
|------------------------------|---------|------------------------------------------------------|
| `CLUSTER_DISTANCE_THRESHOLD` | `0.55`  | Agglomerative cosine cut; lower = more, tighter clusters |
| `ANOMALY_MIN_CLUSTER`        | `8`     | Don't flag anomalies in clusters smaller than this   |
| `ANOMALY_IQR_K`              | `1.5`   | IQR fence multiplier (Tukey k; 3.0 = only extremes)  |
| `DB_HOST/PORT/NAME/USER/PASSWORD` | compose defaults | DB connection                             |

## Re-running

Safe to re-run any time (after new data loads, or to re-tune). It drops and
rebuilds `clusters` / `item_clusters` / `anomalies` from the current
`checkout_items`. Refresh the dashboard to see the new clusters/flags.

## What's next (not in this job)

- **TabPFN** (supervised) can ride on top later: use these clusters as labels to
  *predict* a new item's cluster / expected price at submission time. That's the
  "Submit New Invoice" path in the ontology — a separate step from this
  unsupervised loop.
