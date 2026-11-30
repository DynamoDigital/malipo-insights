# Foundation-Model Fusion Architecture — TFMs + Timeseries + GNN + LoRA

Companion docs: [`ml-graph-approach.md`](ml-graph-approach.md),
[`kg-architecture-concepts.md`](kg-architecture-concepts.md),
[`kg-modules-roadmap.md`](kg-modules-roadmap.md).

> **Scope note.** This is a forward-looking design doc — an *architecture
> suggestion*, not a commitment. It goes beyond the use cases in the current code
> to sketch where a KG-backed, foundation-model system could go, and what it could
> do for the people whose receipts flow through it. Treat it as the north star that
> Modules 1–4 climb toward.

---

## 1. The three "views" of every entity

The insight that ties all the methods together: each entity in Malipo (a line item,
a receipt, a merchant, a customer) can be seen three ways, and each modern model
family specializes in one view.

| View | What it captures | Model family |
|---|---|---|
| **Relational** | Who buys from whom, what clusters with what, graph neighbourhood | **GNN / KGE** |
| **Attribute** | The tabular feature row (price, qty, category, merchant attrs) | **Tabular Foundation Model (TFM)** |
| **Temporal** | How a quantity evolves — price trend, spend, purchase cadence, seasonality | **Timeseries Foundation Model (TS-FM)** |

A unified model fuses all three into one context-aware entity embedding. The **KG is
the integration substrate** that ties the views to the same entity.

---

## 2. The model families (what they are, why they fit)

### Tabular Foundation Models (TFMs)
Pretrained models that do in-context learning over tables — strong with small/medium
labelled data, little or no per-dataset training.

- **TabPFN (v2)** — a transformer pretrained on synthetic tabular tasks; classifies/
  regresses in a single forward pass. Ideal when labels are scarce (early anomaly
  classification, category prediction).
- **CARTE** — *Context-Aware Representation of Table Entries*. Represents each row as
  a little graph (row = center node, columns = attribute edges) and uses graph
  attention, pretrained on a large knowledge base. **This is the natural bridge
  between tables and our KG** — it already thinks graph-first and tolerates messy,
  open-vocabulary strings (great for OCR'd merchant names / item descriptions).

### Timeseries Foundation Models (TS-FMs)
Pretrained for zero/few-shot forecasting. Purchase data is inherently temporal
(`:hasCheckoutDate`, `:hasInvoiceDate`, `:hasLastOrderDate`).

- **Chronos** — tokenizes a series and runs a T5-style LM over it; strong zero-shot.
- **TimesFM** (Google), **Moirai** (Salesforce), **Lag-Llama**, **MOMENT** — similar
  pretrained forecasters.

### LoRA (Low-Rank Adaptation)
Parameter-efficient fine-tuning: freeze the big pretrained model, inject small
trainable low-rank matrices. Adapts a TS-FM (Chronos) or a transformer TFM to
Malipo's own price/spend series cheaply — on modest data, on a single GPU. You get
domain adaptation without the cost (or data hunger) of full fine-tuning.

---

## 3. The unified architecture — "Malipo Entity Encoder"

The elegant composition: **TFM and TS-FM are per-node feature encoders; the GNN is
the relational contextualizer that spreads their signal across the graph; LoRA keeps
adaptation cheap; task heads are swappable.**

```
                     ┌──────────────────────────────────────┐
                     │  Ontop virtual KG  →  materialized      │
                     │  snapshot (SPARQL CONSTRUCT)            │
                     └───────┬───────────┬───────────┬────────┘
            attributes       │   time series         │   edges / structure
                     ▼       ▼                       ▼
         ┌───────────────┐ ┌───────────────┐   (graph adjacency:
         │ Tabular FM    │ │ Timeseries FM │    node & edge types
         │ CARTE/TabPFN  │ │ Chronos/TimesFM│   from the ontology)
         │ + LoRA        │ │ + LoRA        │
         │ → z_tab/node  │ │ → z_time/node │
         └──────┬────────┘ └──────┬────────┘
                │ node features   │
                └────────┬────────┘
                         ▼
              ┌────────────────────────────┐
              │ Heterogeneous GNN           │
              │ (relational contextualizer) │
              │ → z*  fused entity embedding│
              └──────────────┬──────────────┘
                             │
     ┌──────────────┬────────┼────────┬──────────────┐
     ▼              ▼        ▼        ▼              ▼
 Link pred.    Node class. Regression Forecast   Retrieval
 (recommend)   (anomaly/   (fair     (demand,    (similar
               fraud)      price,    spend,       entity
                           credit,   inflation)   search)
                           CO₂)
     └──────────────┴──── write back (closing the loop) ──────┘
                             │
          new DB table → new R2RML → new KG triples
          (:Anomaly, :Recommendation, :recommendsMerchant, :hasEmbedding …)
```

**How it realizes "KG = context, DB = instances":** the DB rows enter as nodes; the
TFM/TS-FM turn each row's attributes and history into dense features; the GNN
contextualizes each node against its KG neighbourhood; the fused `z*` is the
contextualized representation; task heads read it; outputs flow back into the KG.

### Why fuse instead of picking one
- A **price spike** (TS-FM) is only an *anomaly* if it's also out of line with the
  **cluster** (GNN) and the **merchant's attributes** (TFM). One view misleads; the
  fusion is robust.
- Training the GNN on FM-derived node features means you **inherit the foundation
  models' pretraining** (world knowledge, zero-shot priors) instead of learning
  everything from Malipo's limited data.

### Adoption phases (crawl → walk → run)
1. **Crawl** — TFM (TabPFN/CARTE) on the flat line-item table for anomaly/category;
   TS-FM zero-shot for spend forecasting. No GNN yet. *(after Module 0 part 2)*
2. **Walk** — add KGE (PyKEEN) link prediction for recommendation (Module 4 core).
3. **Run** — full HeteroGNN fusion with LoRA-adapted FM features + swappable heads +
   write-back of embeddings as `:hasEmbedding` for retrieval/GraphRAG.

---

## 4. Expanded use cases — beyond the documented four

The current code does OCR, clustering, 1001/1002 anomalies, and 2001/2002
recommendations. The architecture above enables far more. Organized by the formal
ML task it is, the technique, and **who it helps**.

### Task taxonomy

| ML task | Techniques | Example Malipo task |
|---|---|---|
| **Node classification** | TFM + GNN | anomaly, fraud flag, item category, counterfeit-risk |
| **Link prediction** | KGE / GNN | supplier recommendation, group-buy matching, substitute-product |
| **Regression** | GNN + TFM | fair-price estimate, credit score, CO₂ estimate |
| **Forecasting** | TS-FM (+LoRA) | demand, spend, price, inflation nowcast |
| **Community detection** | embeddings + clustering | fraud rings, price cartels, market segments |
| **Retrieval / similarity** | embeddings | "merchants like you", similar baskets, dedup |
| **Sequence / next-item** | TS-FM / sequence model | next purchase, re-order reminder, churn |
| **Generative / explanation** | LLM over KG (GraphRAG) | NL reports, compliance docs, anomaly explanations |

### Use cases, and how they improve lives

The data is receipts from an East African (Kenya/eTIMS, KES, VAT) retail & fleet
context — markets with real information asymmetry, thin credit files, and a large
informal economy. That's precisely where this kind of intelligence has outsized human
value.

1. **Fair-price transparency for consumers & micro-merchants.** Flag when a merchant
   charges above the cluster/region band; give small buyers the price knowledge big
   buyers already have. → *Counters exploitation where it's hardest to see.*
2. **Fuel-card & expense fraud detection.** Graph + timeseries catch phantom fills,
   impossible refuel intervals, and merchant-collusion rings (community detection).
   → *Protects fleet operators and the drivers wrongly suspected.*
3. **Alternative credit scoring for the unbanked.** A small business's receipt history
   — spend stability, supplier diversity, growth trend — is a credit signal for people
   with no formal credit file. → *Opens access to finance for the excluded.* (See §5
   on doing this fairly.)
4. **Supplier discovery & collective bargaining.** Recommend cheaper/closer/reliable
   suppliers; aggregate anonymized demand to enable group buying. → *Levels the
   playing field for SMEs against large incumbents.*
5. **Demand forecasting for tiny shops.** TS-FM forecasts what sells when → stock
   right, waste less, lose fewer sales. → *Thinner margins stretch further.*
6. **Inflation / cost-of-living nowcasting.** Aggregate receipt prices are a real-time,
   granular price index — faster and finer than official CPI. → *A public-good economic
   signal for policymakers, NGOs, journalists.*
7. **VAT-gap & compliance help.** Detect VAT fraud; auto-generate eTIMS-compliant
   records from receipts for honest small traders. → *Lowers the cost of formalizing
   the informal economy.*
8. **ESG / carbon accounting.** Fuel purchases → emissions estimates; automatic Scope
   1/3 reporting from receipts. → *Makes climate reporting feasible for firms that
   can't afford consultants.*
9. **Price-gouging watch in shocks.** During floods/pandemics, detect staple-price
   spikes across graph-linked merchants and alert authorities/NGOs. → *Faster,
   fairer crisis response.*
10. **Personal financial wellness.** Categorize spend, surface silent subscriptions,
    coach budgets (fused embedding + LLM explanation). → *Everyday money confidence.*

#### Further use cases — strongly grounded in the current ontology

These light up classes/relations that are already modeled but otherwise dormant.

11. **Vehicle maintenance & predictive servicing.** A timeseries of service receipts
    per vehicle predicts the next service, flags *over-servicing fraud* (a garage
    billing for work not done), and spots premature part failures. *(TS-FM + node
    classification; grounds on `:Vehicle`, `:concernsVehicle`, `:hasMileage`,
    `:hasCheckoutDate`.)* → *Keeps fleets running; protects owners and honest garages.*
12. **Invoice financing / supply-chain finance.** The procurement chain
    (`:PurchaseOrder`→`:Invoice`→`:PaymentAdvice`, `:hasDueDate`,
    `:hasEarlyPaymentDiscountPercent`, `:settlesInvoice`) predicts payment
    reliability and unlocks factoring / early-payment financing for suppliers waiting
    on receivables. *(Link prediction + regression on payment history.)* → *Closes
    cash-flow gaps that strangle SMEs.*
13. **Supplier reliability / reputation scoring.** A graph-derived trust score per
    `:Merchant` from delivery performance (`:DeliveryNote`, `:hasDeliveryStatus`),
    anomaly rate, and price stability — weights the recommender beyond raw price.
    *(GNN node regression.)* → *Buyers avoid unreliable suppliers, not just dear ones.*
14. **Counterfeit / substandard-goods detection.** An item priced far below its
    `:EtimsProduct` cluster, or an eTIMS-product/price mismatch, is a counterfeit
    signal. *(Node classification; grounds on `:mappedToEtimsProduct`,
    `:hasUnitPrice`, `:Cluster`.)* → *Protects consumers, brands, and the tax base.*
15. **Price-elasticity & profit-optimal pricing (merchant-facing).** Distinct from
    fair-price (#1, consumer-facing): learn how demand responds to price and
    recommend the *profit-optimal* price, not just the market band. *(TS-FM +
    regression; grounds on `:hasUnitPrice`, `:hasQuantity`, `:hasCheckoutDate`.)* →
    *Micro-merchants price competitively without guesswork.*

#### Adjacent — higher value, need more data or new stakeholders

16. **Tax-authority audit targeting (public sector).** The enforcement counterpart to
    #7: community detection over the merchant graph surfaces missing-trader VAT fraud
    and circular-invoicing rings for the revenue authority (KRA) to target audits.
    *(Graph community detection; needs cross-merchant data + authority as stakeholder.)*
    → *Protects public revenue and honest traders.*
17. **AML / transaction-structuring detection.** Smurfing and structuring patterns
    across merchants and time. *(Graph anomaly + sequence models; needs payment-flow
    data beyond receipts.)* → *Keeps the rails clean.*
18. **Anonymized market-research / FMCG demand signals.** Aggregate, anonymized
    category trends as a data product for brands — a platform revenue line. *(Aggregation
    + forecasting.)* → *Funds the platform; the use case most exposed to the privacy
    guardrails in §5, so anonymization is non-negotiable.*

### Where to define new tasks
Any new downstream task slots in as **a new head on `z*`** plus, if its output is
worth persisting, **a new DB table + R2RML block** so the result re-enters the KG.
That's the extension point — you rarely touch the encoder, only add a head and a
mapping.

---

## 5. Responsible-use guardrails (not optional for §4)

Because several use cases touch people's money, credit, and livelihoods:

- **Privacy & consent.** Receipts are sensitive personal/commercial data. Scope by
  tenant, anonymize market benchmarks (already a roadmap correctness requirement),
  and get consent before any cross-party use.
- **Fairness in credit/scoring.** Spend-based scoring can entrench bias (geography,
  gender, informality proxies). Audit for disparate impact; keep a human in the loop;
  prefer *access-expanding* framings over *exclusion* ones.
- **OCR quality = ground truth risk.** Garbage extraction → confident-but-wrong
  insights. Carry extraction-confidence through to every downstream decision.
- **Explainability.** For anomalies/fraud/credit, ship the *why* (the GraphRAG
  explanation head), never an unaccountable score.

---

## 6. How this connects back

- **Reads** come from the Ontop SPARQL endpoint (snapshot export for training).
- **Writes** of every model output follow the closing-the-loop pattern in
  [`kg-architecture-concepts.md`](kg-architecture-concepts.md) §3 — new table → R2RML
  → KG triples — so insights become queryable graph data, not siloed model outputs.
- **Sequencing** stays as the roadmap defines: Module 0 part 2 (JSON extraction) is
  the prerequisite that makes the graph rich enough for any of this; the FM fusion is
  the Module 4 ceiling, not the starting point.
