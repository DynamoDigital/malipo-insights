# KG ↔ Database Mapping (Malipo Insights)

How the live **MALIPO.GenAI** MySQL database maps onto the three-tier knowledge
graph, and — the key question — **which parts of the data become KG instances
and what contextual information the KG adds that the database does not hold.**

Source of truth for the schema: `MySqlDbContextModelSnapshot.cs` and the domain
entities in `MAlIPO.GenAI.Domain.Data/`. Source of truth for behaviour: the
use-cases in `MAlIPO.GenAI.App/UseCases/`.

---

## 0. The core realisation

The relational schema is **deliberately thin**. The business richness —
merchants, billers, vehicles, VAT, per-item discounts, anomalies,
recommendations — is **not in columns**. It is either:

- **buried in `Checkouts.CheckoutData`**, a single `longtext` JSON blob the DB
  cannot query semantically, or
- **computed per-request and thrown away** (anomaly flags, recommended prices,
  cluster averages are never persisted).

So the KG is not a copy of the DB. **The KG's job is to re-expose the structure
the DB flattened, and to persist the meaning of codes the DB emits as bare
integers.** That is the "extra contextual information" this mapping is about.

---

## 1. Tier assignment per table

| DB table | Columns | Ontology class | Tier | Why |
|---|---|---|---|---|
| `Clusters` | `Id`, `ClusterCode`, `IsActive` | `:Cluster` | **2 — materialized** | Stable identity, high-linking, slowly-changing. The analytical hub of the graph. |
| `ClusterItems` | `Id`, `ClusterItemCode`, `Name`, `UnitPrice`, `CheckoutDate`, `ClusteredAt`, `ClusterId`, `CheckoutId` | `:LineItem` | **3 — virtual (R2RML)** | High-volume, append-heavy price observations. Belongs in SQL; exposed live. |
| `Checkouts` | `Id`, `CheckoutData` (JSON blob) | `:Receipt` (+ extracted context) | **3 virtual + 2 enrichment** | Id/blob virtualized; the blob's *contents* are parsed into Tier-2 context. |
| `Users`, `Roles`, `UserRoles`, … | ASP.NET Identity | `:User` | **3 — virtual (or omit)** | Auth infrastructure, not analytical. Keep out of the reasoning graph. |
| *(SQLite)* `ItemCluster`, `ScannedItem` | — | — | **omit** | Vestigial/experimental duplicate of the cluster model; not production. |

---

## 2. The valuable part — what becomes KG instance data, and the context it adds

For each live table, the columns split into **(a)** data that is faithfully
surfaced as-is and **(b)** context the KG *adds* on top.

### 2.1 `Clusters` → `:Cluster` (Tier 2, materialized)

| Column / derived | Becomes | Instance data or added context? |
|---|---|---|
| `ClusterCode` (int) | `:hasClusterCode` ("C00001") | Instance (identity) |
| `IsActive` | `:isActive` | Instance |
| *derived* avg price | `:hasAveragePrice` | **Stays in DB (computed on the fly)** — do not freeze in KG |
| *derived* most-frequent `Name` | `rdfs:label` / representative product | **Added context** — the DB has no "cluster name"; the KG gives the cluster a human/AI-readable identity |
| *new* links | `:usesAlgorithm`, `:mappedToEtimsProduct`, `:recommendsMerchant`, `:coversRegion` | **Added context** — relationships the DB cannot express at all |

**Context the KG adds:** a cluster stops being an opaque auto-increment integer
and becomes a named node linked to its representative product, the eTIMS
catalogue entry, the merchants that sell it, and (roadmap) the geographies it
spans. This is the substrate for the "graph + relationships" vision (IMG_2416).

### 2.2 `ClusterItems` → `:LineItem` (Tier 3, virtual)

| Column | Becomes (via R2RML) | Instance data or added context? |
|---|---|---|
| `Name` | `:hasItemName` | Instance |
| `UnitPrice` | `:hasUnitPrice` | Instance (volatile) |
| `CheckoutDate` | `:hasInvoiceDate` | Instance (volatile) |
| `ClusteredAt` | *(available)* | Instance (volatile) |
| `ClusterId` (FK) | `:assignedToCluster` → `:Cluster` | Instance edge |
| `CheckoutId` (FK) | link → `:Receipt` | Instance edge |
| *new* | `:hasAnomaly` → `:anomaly-code-1001/1002` | **Added context** — ties a price observation to the *meaning* of the anomaly, resolvable via SKOS |
| *new* | `:hasLastOrderDate` → lifetime reasoning | **Added context** — input the AI uses for 1002 flags |

**Context the KG adds:** each price point gains typed links to its cluster, its
anomaly semantics, and its lifetime context — so the AI can ask "show every
price anomaly for brake-pad-like items in the last 90 days across clusters"
in one SPARQL query, which is impossible against the bare table.

### 2.3 `Checkouts.CheckoutData` → the enrichment goldmine (Tier 2 context)

This JSON blob (shape = `CheckoutVm` / `invoice1_schema.json`) is where the KG
earns its keep. None of the following are DB columns; all are **added context**
extracted from the blob and attached to `:checkout-{Id}`:

| JSON path (in blob) | Ontology target | Added context |
|---|---|---|
| `merchant{Name,Address,Tel,Email,Web}` | `:Merchant` + `:hasBiller`/`:soldBy` | Merchant master data & relationships — **no Merchants table exists** |
| `biller{Id,Name,Mobile,Email,BillerType}` | `:Biller`, `:hasBillerType` → `:biller-type-merchant` | Structured party + typed biller category |
| `vehicle{Reg,Make,Model,Chassis,Engine,Mileage,Year}` | `:Vehicle` + `:concernsVehicle` | Full automotive context (service-invoice domain) |
| `VAT`, `Labour`, `DiscountPercent`, `Total` | `:hasVAT`/`:hasLabour`/`:hasDiscountPercent` + `:TaxDetail` | Tax & financial breakdown — **no tax table exists** |
| `checkoutItems[].{vatId,discountPercent,uom,description}` | per-item `:TaxDetail`, units | Per-line tax/unit context lost in the flat `ClusterItems` table |

**This is the single biggest source of "extra contextual information about the
underlying data."** The DB stores the receipt as text; the KG turns it into a
queryable graph of who sold what, to which vehicle, with what tax treatment.

### 2.4 Computed-and-discarded outputs → persist as context (optional Tier 2)

The APIs compute these per request and return them without storing them:

| Output | Where produced | KG option |
|---|---|---|
| Anomaly flags `1001`/`1002` | `VerificationAndRecommendationUseCase` | Materialize `:Anomaly` events linked to `:LineItem` + `prov:wasGeneratedBy` the API run — gives the AI a **history** of anomalies the DB has no table for |
| Recommended price (cluster min) | `GetInvoicesWithLowestPrice` | `:Recommendation` + `:rec-term-2001` |
| Cluster average / min / max | `ClustersRepository` (query-time) | Keep virtual; expose as SPARQL aggregate, don't freeze |

---

## 3. Code → vocabulary bridge (why SKOS)

The system emits bare tokens: anomaly `"1001"`, term `"2001"`, biller type
`"MERCHANT"`. On their own they carry no meaning to a reasoning layer. Tier 2
(`malipo-insights.reference.abox.ttl`) pins each to a `skos:Concept` with a
label, description and scope note. Both the virtualized transactional data and
the AI layer dereference the *same* concept, so "1001" everywhere means exactly
"Price anomaly (IQR method)".

---

## 4. Spec vs. implementation (status flags in the T-Box)

The T-Box annotates every key class with `:implementationStatus`:

- **implemented** — `:Cluster`, `:LineItem`, `:Anomaly`, `:User`, `:Recommendation`
- **partial** — `:Receipt`, `:Biller`, `:Merchant`, `:Vehicle`, `:TaxDetail`
  (exist only inside `CheckoutData`, not as columns)
- **spec-only** — `:EtimsProduct`, `:BaseCluster`, `:Server`, `:GeographicRegion`,
  and the procurement-integrated document types `:Invoice` (supplier),
  `:PurchaseOrder`, `:DeliveryNote`, `:PaymentAdvice`, `:BankAccount`,
  `:ContactPerson` (adopted from procurement.ttl; no DB backing yet)

This lets anyone building on the KG see immediately which concepts have real
backing data today versus which are roadmap.

---

## 5. Build order (how to stand this up)

1. Load `malipo-insights.tbox.ttl` + `malipo-insights.reference.abox.ttl` into
   the triplestore (Tier 1 + Tier 2).
2. Point an OBDA engine (Ontop) at MySQL with `mappings/malipo-r2rml.ttl`
   (Tier 3). SPARQL now spans clusters + live price observations.
3. Add the `CheckoutData` JSON-extraction step (MySQL `JSON_TABLE` view or an
   Ontop lens) to surface merchant/biller/vehicle/VAT context (§2.3).
4. (Optional) Materialize anomaly/recommendation events as they are produced,
   for historical analytics.
