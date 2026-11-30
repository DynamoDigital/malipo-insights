# Way Forward — KG-Driven AI on top of MALIPO.GenAI

How to turn the current backend + ontology into a **Python AI system that uses
the knowledge graph to process invoices and produce insights**. Written to be
actionable: what exists, what's missing, the concrete next steps, and effort.

Companion docs: [`MALIPO-GenAI-system.md`](MALIPO-GenAI-system.md) (backend),
[`../ontology/KG-DB-mapping.md`](../ontology/KG-DB-mapping.md) (DB↔KG mapping).

---

## 1. Target architecture

```
          ┌─────────────────────────────────────────────┐
          │        Python AI / Insights layer           │
          │  (SPARQL + embeddings + LLM over the KG)     │
          └───────────────▲───────────────┬─────────────┘
                          │ SPARQL        │ insights / recs
          ┌───────────────┴───────────────▼─────────────┐
          │     Knowledge Graph (Ontop VKG + store)       │
          │  T-Box + Tier-2 reference/SKOS (materialized) │
          │  Tier-3 live tables via R2RML (virtual)       │
          └───────────────▲───────────────▲─────────────┘
                          │ R2RML/SQL     │ JSON extract
          ┌───────────────┴───────────────┴─────────────┐
          │   MySQL: Checkouts / Clusters / ClusterItems  │
          │   (populated by the .NET MALIPO.GenAI API)    │
          └───────────────────────────────────────────────┘
```

The .NET backend keeps owning transactional writes. The KG is a **read/reasoning
layer**. The Python AI never touches MySQL directly — it queries the KG, which
gives it typed, linked, meaning-rich data instead of opaque blobs and integers.

---

## 2. What has been done

- ✅ **Backend** implements clustering, IQR price-anomaly, lifetime-anomaly (LLM),
  OCR (LLM), cheapest-source recommendation, and an Admin cluster API. (§5–6 of
  the system doc.)
- ✅ **Ontology (T-Box)** — 40 classes aligned to schema.org/SKOS/PROV/QUDT,
  with tier + implementation-status annotations. Includes a `:CommercialDocument`
  hierarchy (`:Receipt` — the former `:Invoice` checkout — plus supplier
  `:Invoice`, `:PurchaseOrder`, `:DeliveryNote`, `:PaymentAdvice`) integrated from
  a prior Enterprise Procurement Ontology (`ontology/procurement.ttl`).
- ✅ **Tiered KG design** — Tier-2 reference/SKOS vocabularies
  (`malipo-insights.reference.abox.ttl`), Tier-3 R2RML mapping
  (`mappings/malipo-r2rml.ttl`), worked-example fixture, and the DB↔KG mapping.
- ✅ **Client-facing module roadmap** — see [`kg-modules-roadmap.md`](kg-modules-roadmap.md)
  (merchant-tenant dashboards, supplier recommendation, cluster explorer, KG-native ML).

## 3. What is pending

- ⛔ **No triplestore / OBDA engine stood up** — the mappings are written but not
  deployed.
- ⛔ **`CheckoutData` JSON is not unpacked** — the richest context (merchant,
  biller, vehicle, VAT, per-item tax) is still trapped in the blob.
- ⛔ **No Python AI layer** — nothing yet queries the KG for insights.
- ⛔ **Anomalies/recommendations are ephemeral** — not persisted, so no history
  to learn from.
- ⛔ **No multi-tenancy** — the backend has a single seeded `Admin` role and every
  business endpoint requires it (system doc §4). The client-facing modules
  ([`kg-modules-roadmap.md`](kg-modules-roadmap.md)) assume per-merchant tenant
  scoping + anonymized benchmarks, which is **net-new auth work with no backend
  foundation today**. Either build a tenancy layer or descope early modules to a
  single-tenant/internal view first.
- ⚠️ **Spec vs. code drift** — merchants/eTIMS/geographies, and all
  procurement document types (`:Invoice`/`:PurchaseOrder`/`:DeliveryNote`/
  `:PaymentAdvice`), are schema-only (no backing data).

---

## 4. Concrete next steps (ordered, with effort)

Effort key: **S** ≈ ≤1 day, **M** ≈ 2–4 days, **L** ≈ 1–2 weeks.

### Step 1 — Stand up the KG (OBDA) · **M**
- Deploy **Ontop** (SPARQL endpoint over MySQL) in Docker.
- Load `malipo-insights.tbox.ttl` + `malipo-insights.reference.abox.ttl`;
  register `mappings/malipo-r2rml.ttl` against the MySQL connection.
- **Done when:** `SELECT ?item ?price ?clusterCode WHERE { ?item a :LineItem ; :hasUnitPrice ?price ; :assignedToCluster [ :hasClusterCode ?clusterCode ] }`
  returns live rows.
- *How:* `ontop-docker` image + a `.properties` JDBC file; mount the three TTLs.

### Step 2 — Unpack `CheckoutData` into context · **M**
- Add a MySQL view using `JSON_TABLE` (or an Ontop lens) projecting
  `merchant.*`, `biller.*`, `vehicle.*`, `VAT`, per-item `vatId/discountPercent/uom`
  from the blob to columns.
- Extend the R2RML with triples maps over that view → `:Merchant`, `:Biller`,
  `:Vehicle`, `:TaxDetail` linked to `:checkout-{Id}`.
- **Done when:** SPARQL can return "merchant + vehicle + VAT for checkout X".
- *This is the highest-value step* — it is where the KG adds information the DB
  threw away (see KG-DB-mapping §2.3).

### Step 3 — Python AI client over the KG · **M**
- Python service using `SPARQLWrapper` / `rdflib` to query the Ontop endpoint.
- Wrap common questions as functions: price-anomaly history, cross-cluster
  cheapest source, merchant price comparison, VAT exposure by period.
- Add semantic item-matching: embed `mostFrequentItemName` per cluster
  (sentence-transformers) for similarity beyond fuzzy string match — store
  vectors keyed by cluster IRI so results join back to the KG.
- **Done when:** a function takes an item name and returns, from the KG,
  the matching cluster, its price band, anomalies, and cheapest merchant.

### Step 4 — Persist anomaly/recommendation events · **S–M**
- Have the .NET pipeline (or a Python consumer) write `:Anomaly` /
  `:Recommendation` individuals with `prov:wasGeneratedBy` the API run.
- **Done when:** "all 1001 anomalies for cluster C00042 last quarter" is queryable.
- Gives the AI a training/analytics history the current system discards.

### Step 5 — LLM insights over the graph (GraphRAG) · **L**
- Feed KG subgraphs (cluster + items + anomalies + merchant/vehicle context) as
  grounding to an LLM to generate natural-language insights and recommendations.
- Use the existing LLM configs (GoogleAI/Groq/Ollama) for consistency.
- **Done when:** "summarize pricing risk for merchant X this month" returns a
  grounded narrative citing KG facts.

### Step 6 — Close spec gaps as data appears · **M, ongoing**
- Integrate the **eTIMS** catalogue → populate `:EtimsProduct`, link via
  `:mappedToEtimsProduct`.
- Add **geographies** → `:GeographicRegion` + `:coversRegion` for the IMG_2416
  relationship/geo-plot vision.

---

## 5. Recommended immediate action

Do **Step 1 + Step 2** first (≈1–1.5 weeks combined). They convert the KG from a
set of files into a live, queryable layer that already exposes more than the raw
DB — a demonstrable win — and unblock all Python AI work (Steps 3–5).

## 6. Data contracts to standardize on

- **Clustering/matching input:** `checkout_example.json` shape —
  `items[].checkoutItems[].{name, unitPrice, quantity, subTotal, description, LastOrderDate}`.
- **OCR extraction target:** `invoice1_schema.json` — the structured invoice the
  OCR LLM fills; it is also the richest source for Step 2 enrichment.
- **Code semantics:** anomaly `1001/1002`, term `2001/2002` → resolve via the
  SKOS concepts in `malipo-insights.reference.abox.ttl`.
