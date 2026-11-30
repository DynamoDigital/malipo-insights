# KG Architecture Concepts — Where the Ontology Sits & How ML Plugs In

Companion docs: [`kg-modules-roadmap.md`](kg-modules-roadmap.md),
[`way-forward.md`](way-forward.md), [`../ontology/KG-DB-mapping.md`](../ontology/KG-DB-mapping.md).

This doc captures the mental model behind the 3-tier KG + Ontop setup: where the
ontology physically lives, why Ontop is a *read layer* and not a compute engine,
and how ML results flow back in to become first-class graph data.

---

## 1. Where the ontology sits

**The ontology is not in the database.** This is the single most common point of
confusion. The layout:

```
┌─────────────────────────────────────────────────────────────┐
│  DISK (version-controlled repo)                               │
│   ontology/malipo-insights.tbox.ttl       ← the ONTOLOGY      │
│   ontology/malipo-insights.reference...   ← Tier-2 SKOS/ref   │
│   ontology/mappings/malipo-r2rml.ttl      ← the MAPPINGS      │
└───────────────┬───────────────────────────────────────────────┘
                │  mounted as files at container startup
                ▼
┌─────────────────────────────────────────────────────────────┐
│  ONTOP  (JVM, in memory)                                      │
│   • T-Box loaded   → classes, hierarchy, equivalences         │
│   • R2RML loaded   → table↔class, column↔property             │
│   • JDBC connected → can run SQL                              │
│   Exposes :8080/sparql                                        │
└───────────────┬───────────────────────────────────────────────┘
                │  rewrites SPARQL → SQL at query time
                ▼
┌─────────────────────────────────────────────────────────────┐
│  MariaDB (malipo-db)                                          │
│   Checkouts | Clusters | ClusterItems                         │
│   ↑ plain relational rows. NO triples. NO ontology.           │
└─────────────────────────────────────────────────────────────┘
```

The ontology exists in **three senses**:

| Sense | Where | Note |
|---|---|---|
| **At rest** | `.ttl` text files in the repo | The canonical artifact you edit. |
| **At runtime** | Loaded into Ontop's JVM memory on boot | Editing a `.ttl` needs `docker compose restart ontop` to take effect. |
| **Conceptually** | A *virtual* graph | Tier-3 triples (`:LineItem`, `:Receipt`) never physically exist — Ontop synthesizes them per query from SQL rows. |

**One-liner:** the database holds the *data*, the ontology holds the *meaning*,
Ontop joins them at query time and stores nothing.

### How the tiers map to this

The T-Box annotations (`:kgTier`) already encode where each concept's instances
come from:

- **tier-1-only** — schema concept, no instances yet (`:CommercialDocument` abstract superclass).
- **tier-2-reference** — materialized reference/SKOS data (`:Cluster`, anomaly codes, status schemes).
- **tier-3-virtual** — stays in MySQL, exposed live via R2RML (`:LineItem`, `:Receipt`, `:User`).

---

## 2. Ontop relates to ML as a read/feature layer — the critical reframe

**Ontop does not run ML. Ontop is where ML gets its data from.** It is a semantic
query layer, not a model server, trainer, or compute engine. Division of labour:

| Job | Who does it |
|---|---|
| Store transactional data | MariaDB |
| Give it semantic structure; join context declaratively | Ontop (SPARQL) |
| Run DBSCAN / IQR / z-score / embeddings | **Python (pandas + scikit-learn / PyTorch)** |
| Persist ML results | DB write path — **not** Ontop (it is read-only) |

The flow is always:

```
SPARQL query  →  table of bindings  →  DataFrame  →  model  →  results
   (Ontop)          (JSON/CSV)          (pandas)
```

### Concrete example — the 1001 price anomaly via the KG

Reads features through the ontology instead of raw SQL (same terms as the smoke test):

```python
import requests, pandas as pd

QUERY = """
PREFIX : <http://example.org/ontology/malipo-insights#>
SELECT ?item ?price ?clusterCode WHERE {
  ?item a :LineItem ;
        :hasUnitPrice ?price ;
        :assignedToCluster [ :hasClusterCode ?clusterCode ] .
}
"""
r = requests.post("http://<host>:8080/sparql",
                  data={"query": QUERY},
                  headers={"Accept": "application/sparql-results+json"})
rows = [{k: v["value"] for k, v in b.items()}
        for b in r.json()["results"]["bindings"]]
df = pd.DataFrame(rows); df["price"] = df["price"].astype(float)

def flag(g):
    q1, q3 = g["price"].quantile([0.25, 0.75]); iqr = q3 - q1
    g["anomaly"] = (g["price"] < q1 - 1.5*iqr) | (g["price"] > q3 + 1.5*iqr)
    return g
flagged = df.groupby("clusterCode", group_keys=False).apply(flag)
```

**Why pull features through SPARQL rather than `SELECT * FROM ClusterItems`:**

1. **Semantic joins for free.** `:assignedToCluster [ :hasClusterCode ?x ]` traverses a
   foreign key by *meaning*, not by remembering `ClusterItems.ClusterId = Clusters.Id`.
2. **Decoupling.** If the DB schema changes, you fix the R2RML mapping once — the
   SPARQL query and ML code are untouched. The model sees the stable ontology.
3. **Enrichment.** The same query can pull in SKOS labels, merchant/VAT/vehicle
   context (once the `CheckoutData` blob is extracted) in one shot.

---

## 3. Closing the loop — ML results become new KG triples

Your ontology already has `:Anomaly`, `:Recommendation`, `:recommendsMerchant` —
these exist so ML output can re-enter the graph as first-class data.

```
  Ontop ──SPARQL──▶ Python ML ──writes──▶ new DB table (ML_Anomalies)
    ▲                                            │
    └───────── new R2RML mapping exposes ────────┘
               it as :Anomaly individuals
```

1. Python reads raw `:LineItem`s via SPARQL.
2. Computes anomalies/recommendations, writes them to a **new table Python owns**
   (e.g. `ML_Anomalies`), kept separate from the C#/EF system-of-record tables.
3. A small R2RML block exposes that table as `:Anomaly` / `:Recommendation`
   individuals linked back to their `:LineItem` (via `:hasAnomaly` / `:hasRecommendation`).
4. The KG now holds **both** raw data and ML-derived insight, queryable together:
   *"every anomalous fuel purchase with its merchant and the 1001 code."*

This is the KG-native-ML idea of roadmap Module 4: the graph is the shared
substrate both the dashboard and the next model query.

---

## 4. The hard constraint: Ontop is read-only

Ontop translates SPARQL → SQL `SELECT`. It **cannot `INSERT`**. Every write goes
through the database directly:

- **System-of-record writes** (new invoices, clusters) → C#/EF, the sole authority.
- **Derived ML outputs** → a dedicated Python-owned table, never conflicting with
  the C# tables.

Ontop then *re-reads* that on the next query. This read/write split is why the
Python analytics layer and the C# transactional app can coexist without stepping
on each other — covered in [`way-forward.md`](way-forward.md).
