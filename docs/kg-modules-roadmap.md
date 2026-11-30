# KG Visualization & Analytics Modules — Roadmap & Spec

Target subject of every view: **a specific merchant/business tenant** using Malipo.
All modules read from the SPARQL/OBDA endpoint, are **query-scoped** (never load the
whole virtual graph), and are **tenant-isolated** (a merchant sees only their own
receipts + *anonymized* market benchmarks).

Companion docs: [`../ontology/KG-DB-mapping.md`](../ontology/KG-DB-mapping.md),
[`way-forward.md`](way-forward.md), [`MALIPO-GenAI-system.md`](MALIPO-GenAI-system.md).

**Status legend:** ✅ done · 🟡 in progress · ⬜ not started · 🔒 blocked (dependency)

---

## 0. Master module table

| # | Module | Type | Question it answers (for a merchant tenant) | Key KG inputs | Data readiness | Effort | Depends on | Status |
|---|---|---|---|---|---|---|---|---|
| 0 | **Foundation: OBDA endpoint + tenancy** | Infra | — (enables all) | T-Box, reference A-Box, R2RML, `CheckoutData` extraction | Partial (schema done; blob extraction pending) | M | — | 🟡 |
| 1 | **Spend & Savings dashboard** | Dashboard (charts) | "Where do I spend, and where am I overpaying vs market?" | `:Receipt`→`:LineItem`→`:Cluster`; cluster avg/min; `:hasUnitPrice`, `:hasInvoiceDate` | Good (needs tenant scoping) | M | #0 | ⬜ |
| 2 | **Supplier recommendation + comparison** | Graph + engine | "Which supplier is cheapest for this basket?" | `:LineItem`→`:Cluster`→merchants; `GetInvoicesWithLowestPrice` logic | Good (merchant data in blob) | M–L | #0, #1 | ⬜ |
| 3 | **Cluster explorer** | Node-link + distribution | "What's in a category, and which prices are anomalous?" | `:Cluster`, `:ClusterItem`/`:LineItem`, `:Anomaly` 1001, `:hasAveragePrice` | Good | M | #0 | ⬜ |
| 4 | **KG-native ML recommender** | Engine (ML) | "Which supplier will serve me best (predicted)?" | Whole tenant subgraph; embeddings / personalized PageRank | Needs #1–#3 + history | L | #0, #1, #2 | 🔒 |

Effort key: **S** ≤1d · **M** 2–4d · **L** 1–2wk.

---

## Shared prerequisite — why Module 0 gates everything

The live `Checkouts` table is only `Id` + a `CheckoutData` JSON blob — **there is no
merchant column**. So "scope the view to merchant X" is impossible until the blob is
parsed into structured party data (way-forward Step 2). This is the critical path.

**Module 0 — Foundation checklist**
- [ ] Deploy Ontop (SPARQL endpoint) over MySQL in Docker
- [x] T-Box authored (`malipo-insights.tbox.ttl`)
- [x] Tier-2 reference + SKOS vocabularies authored (`malipo-insights.reference.abox.ttl`)
- [x] Tier-3 R2RML mapping authored (`mappings/malipo-r2rml.ttl`)
- [ ] Load T-Box + reference A-Box into the triplestore
- [ ] Register R2RML; verify a live SPARQL query returns `:LineItem` rows
- [ ] **`CheckoutData` JSON extraction** → surface `:Merchant`/`:Biller`/`:hasTaxId` as queryable (JSON_TABLE view or Ontop lens)
- [ ] **Tenancy layer:** resolve a merchant → party IRI; enforce per-tenant query filter (named graph or mandatory `?doc :hasBiller <tenantIRI>` filter) + access control
- [ ] Benchmark anonymization rule (market aggregates must not leak other tenants' raw rows)
- [ ] Reusable SPARQL client/service the front-end calls
- **Definition of done:** a request carrying a tenant id returns only that merchant's receipts, plus anonymized market stats, over live data.

---

## 1. Spend & Savings dashboard  *(recommended MVP)*

**Purpose:** the merchant's at-a-glance view of spend by category (cluster) and where
they pay above the market band.

**Specific advantages**
- Runs almost entirely on **data you already have** (clusters + prices); fastest path to visible value.
- Pure **dashboard** (bars/lines/bands) — no graph-layout complexity.
- Produces the "**overpaid vs market = X**" headline that justifies the whole platform to a client.
- Becomes the KPI surface the other modules link into.

**KG inputs:** `:Receipt`→`:hasLineItem`→`:LineItem`; `:LineItem :assignedToCluster :Cluster`; `:hasUnitPrice`, `:hasInvoiceDate`, `:hasQuantity`; cluster `AVG/MIN` (SPARQL aggregate).

**Approach / views:** spend-by-cluster bar; spend trend over `:hasInvoiceDate`; per-item price vs cluster min/avg/max band (overpay = unitPrice − clusterMin); savings-opportunity table ranked by (overpay × quantity).

**Tenancy:** every query filtered to the tenant's receipts; market bands computed across all tenants but returned anonymized.

**Done/Undone checklist**
- [ ] SPARQL: tenant spend grouped by cluster
- [ ] SPARQL: cluster price band (min/avg/max) over filtration window
- [ ] Metric: per-item overpay vs market; aggregate savings headline
- [ ] Chart: spend-by-cluster (bar) + trend (line) + price-band (per item)
- [ ] Savings-opportunity ranked table
- [ ] Date-range / filtration-period control
- [ ] Empty/low-data states (new merchant, cluster with <N prices)
- **Definition of done:** merchant sees categorized spend, a market-relative price band per item, and a quantified savings headline, scoped to their data.

---

## 2. Supplier recommendation + comparison

**Purpose:** the visual + engine for your stated goal — "recommend better suppliers for
a given customer" — at basket level.

**Specific advantages**
- Directly operationalizes the existing `GetInvoicesWithLowestPrice` logic, extended to **multi-item basket optimization**.
- The **bipartite item↔merchant graph** is the one place node-link viz genuinely beats a table (shows cheapest-per-item vs best-single-supplier trade-off).
- Immediate, monetizable output: "switch to supplier M, save X on this basket."
- Foundation the ML recommender (#4) later replaces/augments.

**KG inputs:** basket item names → `ClusterMatchingUseCaseHelper`-style match → `:Cluster`; cluster's `:LineItem`s → their `:Receipt :hasBiller/:Merchant`; `:hasUnitPrice`; optional `:Anomaly` rate, `:GeographicRegion`.

**Approach:** (a) per-item cheapest merchant; (b) best **single** merchant for the whole basket (coverage × price); (c) node-link render with edge = price, cheapest path highlighted; (d) rank by price, optionally weighted by supplier anomaly rate / proximity.

**Tenancy:** basket comes from the tenant; candidate suppliers drawn market-wide; competitor identities shown per your disclosure policy (may be anonymized to "Supplier A/B").

**Done/Undone checklist**
- [ ] Basket input (from tenant history or ad-hoc item list)
- [ ] Item→cluster matching reachable via SPARQL/service
- [ ] Algo: cheapest-per-item
- [ ] Algo: best single-supplier basket (coverage-aware)
- [ ] Ranking weights (price, anomaly rate, geography) configurable
- [ ] Bipartite graph render (Cytoscape/Sigma) with cheapest path highlighted
- [ ] "Estimated savings vs current" per recommendation
- [ ] Supplier-identity disclosure/anonymization policy applied
- **Definition of done:** given a tenant basket, returns ranked suppliers with quantified savings and a comparison graph.

---

## 3. Cluster explorer

**Purpose:** a visual Admin-Panel — inspect a category (cluster), its members, price
distribution, and anomalies.

**Specific advantages**
- Turns the opaque auto-increment cluster code into an explorable, named category.
- Surfaces **1001 price anomalies** visually for human review (ties to the existing Admin reassign flow).
- Doubles as a **data-quality tool** (spot mis-clustered items, merge/split candidates).
- Low data risk — clusters/items are the best-populated part of the DB.

**KG inputs:** `:Cluster` (`:hasClusterCode`, `:isActive`, derived representative name = most-frequent `:hasItemName`); member `:LineItem`s (`:hasUnitPrice`, `:hasInvoiceDate`); `:hasAnomaly`→`:anomaly-code-1001`.

**Approach:** cluster hub + item spokes (node-link) *and* a price distribution (box/violin) with the tenant's purchases marked and anomalies flagged; drill from dashboard category → this view.

**Tenancy:** cluster structure is market-wide (shared), but the tenant's own items within it are highlighted; other tenants' rows anonymized.

**Done/Undone checklist**
- [ ] SPARQL: cluster + members + representative name
- [ ] SPARQL: price distribution stats; flag 1001 items
- [ ] Node-link cluster view (hub/spoke)
- [ ] Price distribution chart with tenant purchases overlaid
- [ ] Drill-in from Module 1 category
- [ ] (Optional) hook to Admin reassign-item action
- **Definition of done:** selecting a cluster shows its members, representative name, price distribution, and flagged anomalies, with the tenant's items highlighted.

---

## 4. KG-native ML recommender

**Purpose:** predictive supplier recommendation using graph structure, beyond price lookup.

**Specific advantages**
- Highest ceiling — captures latent "merchants that suit merchants like you" signal a price query can't.
- Leverages the KG as a KG (embeddings / graph walks), not just a query store.
- Powers personalization + cold-start via similarity, and feeds GraphRAG narratives.

**KG inputs:** the full tenant subgraph + market graph: tenant→receipts→items→clusters→merchants; embeddings (RDF2Vec/TransE) or personalized PageRank from the tenant node.

**Approach:** build customer↔cluster↔merchant graph; train embeddings or run PPR for link prediction (tenant→merchant); evaluate against held-out purchases; serve top-N with explanations.

**Why 🔒 blocked:** needs the endpoint (#0), the price baseline (#1–#2) to beat, and **enough historical breadth** to train. Build after 1–3 are live.

**Done/Undone checklist**
- [ ] Export tenant+market subgraph for training
- [ ] Choose method (RDF2Vec / TransE / personalized PageRank) + baseline = Module 2
- [ ] Train + offline eval (precision@k vs price baseline)
- [ ] Explanation layer ("recommended because similar merchants…")
- [ ] Serving API + fallback to Module 2 when confidence low
- [ ] Guard against leakage/overfitting to a single tenant
- **Definition of done:** predictive top-N supplier recs that measurably beat the price-only baseline on held-out data, with explanations.

---

## Sequencing (critical path)

```
#0 Foundation (endpoint + blob extraction + tenancy)
      ├── #1 Spend/Savings dashboard  (MVP, ship first)
      ├── #3 Cluster explorer          (parallel with #1)
      └── #2 Supplier recommendation   (after #1 baseline)
                 └── #4 KG-native ML    (after #1–#3 + history)
```

## Data-readiness caveats (do not skip)
- **Merchant/tenant identity lives in the `CheckoutData` blob**, not a column → Module 0's extraction step is a hard prerequisite for *any* per-merchant scoping.
- **Cluster averages are computed, not stored** → always aggregate live; never cache stale bands.
- **Procurement document types (PO/Delivery/PaymentAdvice) are spec-only** → no viz for them until that data exists; excluded from these four modules by design.
- **Anonymization is a correctness requirement**, not a nicety — market benchmarks must never expose another tenant's raw receipts.
