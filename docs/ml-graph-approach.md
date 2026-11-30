# Graph Representation Learning — GNN / KGE Approach

Companion docs: [`kg-architecture-concepts.md`](kg-architecture-concepts.md),
[`ml-foundation-models-architecture.md`](ml-foundation-models-architecture.md),
[`kg-modules-roadmap.md`](kg-modules-roadmap.md) (Module 4).

The goal: a **contextualized model** where DB rows are *instances* and the KG is
*context*. That framing is exactly graph representation learning. This doc covers
the two techniques (KGE, GNN), how our ontology maps onto them, and the practical
pipeline.

---

## 1. The framing → the technique

> "DB data becomes instances, KG data is contextual."

This maps cleanly onto **knowledge-graph embeddings (KGE)** and **graph neural
networks (GNN)**. In both, each instance (a node from a DB row) gets a learned
vector whose value is determined by its graph neighbourhood — literally
"contextualized," the same way a BERT token embedding depends on surrounding words.

| Your phrase | The technique |
|---|---|
| "DB data becomes instances" | nodes/entities — one per `:LineItem`, `:Receipt`, `:Merchant`, `:Cluster` |
| "KG data is contextual" | typed edges + class hierarchy = the message-passing structure |
| "contextualized model" | KGE or GNN embeddings — trained once, reused across tasks |

---

## 2. KGE vs GNN — when to use which

| | KGE (TransE, ComplEx, RotatE, RGCN) | GNN (GraphSAGE, GAT, HeteroGNN) |
|---|---|---|
| **Input** | A list of `(head, relation, tail)` triples | A graph with node features + typed edges |
| **Learns** | One vector per entity + per relation | A function that aggregates neighbourhood features |
| **Node features** | None (structure only) | Rich attributes (price, name-embedding, dates) |
| **Best for** | Link prediction on a fixed graph | Tasks needing attributes + inductive (new nodes) |
| **Library** | **PyKEEN** | **PyTorch Geometric (PyG)** / DGL |
| **Start here if** | You want fast recommendation from structure alone | You have good per-node features to exploit |

For Malipo: **start with KGE (PyKEEN) for recommendation** (structure is enough and
it's self-supervised), move to a **heterogeneous GNN** once node features (price
stats, name embeddings, merchant attributes) are rich enough to add signal.

---

## 3. Our ontology is already a heterogeneous graph

A HeteroGNN consumes the ontology natively: **node types = classes, edge types =
object properties.** No flattening to text, no feature engineering of the joins.

**Node types** (from the T-Box): `:LineItem`, `:Receipt`, `:Cluster`, `:Merchant`,
`:Biller`, `:Vehicle`, `:EtimsProduct`, `:GeographicRegion`, `:User`.

**Edge types** (object properties):

```
:Receipt  --:hasLineItem-->      :LineItem
:LineItem --:assignedToCluster-->:Cluster
:Receipt  --:hasBiller-->        :Biller       (biller.MERCHANT ⇒ :Merchant)
:LineItem --:hasAnomaly-->       :Anomaly
:LineItem --:hasRecommendation-->:Recommendation --:recommendsMerchant--> :Merchant
:Merchant --:coversRegion-->     :GeographicRegion
:Receipt  --:concernsVehicle-->  :Vehicle
:LineItem --:mappedToEtimsProduct--> :EtimsProduct
```

**Node features** (datatype properties): `:hasUnitPrice`, `:hasQuantity`,
`:hasCheckoutDate`, `:hasItemName` (→ a text embedding), `:hasAveragePrice`,
`:hasClusterCode`, `:hasTaxId`, `:hasVAT`.

---

## 4. Task mapping — the Malipo use cases as graph-ML tasks

| Roadmap use case | Graph-ML task | Technique | Labels? |
|---|---|---|---|
| **Merchant recommendation (2002)** | **Link prediction** `(customer)→[buysFrom]→(merchant)` | KGE / GNN | **Self-supervised** — existing edges are positives |
| Price recommendation (2001) | Edge/node regression | GNN regression | Weak (observed prices) |
| Price anomaly (1001) | Node scoring / classification | GNN + outlier head | Unsupervised |
| Item clustering | Embedding clustering | KGE/GNN → KMeans/DBSCAN | Unsupervised |
| Fraud rings / cartels | Community detection | Graph clustering on embeddings | Unsupervised |

**The headline:** *merchant recommendation is literally link prediction* — predict
the missing `(customer)→(merchant)` edge. It needs **no manual labels**: your
existing purchase edges are the positive examples, random non-edges the negatives.
This is the single highest-value, lowest-friction graph-ML task in the system.

---

## 5. Practical pipeline

### The catch: train on a materialized snapshot, not the live endpoint

Ontop's virtual graph is optimized for queries, not for iterating over millions of
triples during training. **Export a snapshot** via SPARQL `CONSTRUCT`/`SELECT` → a
triple list or a PyG graph object. Re-export on a schedule to refresh.

```
(item-1001, assignedToCluster, cluster-1)
(item-1001, hasUnitPrice, "22.50")
(receipt-aaaa1, hasLineItem, item-1001)
(receipt-aaaa1, hasBiller, merchant-shell-cbd)   ← after CheckoutData extraction
```

### KGE recommendation with PyKEEN (sketch)

```python
from pykeen.pipeline import pipeline
from pykeen.triples import TriplesFactory

tf = TriplesFactory.from_path("malipo_triples.tsv")   # the SPARQL export
train, test = tf.split([0.9, 0.1])

result = pipeline(training=train, testing=test,
                  model="RotatE", training_kwargs=dict(num_epochs=200))

# Rank candidate merchants for a customer = score (customer, buysFrom, ?merchant)
result.model.get_tail_prediction_df("customer-123", "buysFrom",
                                     triples_factory=tf).head(10)
```

### GNN with PyG (when features matter)

A `HeteroData` graph with the node/edge types above; an `RGCNConv`/`HGTConv`
encoder; a link-prediction or node-classification head. The node features are the
datatype-property values (price normalized, name → text embedding, dates → cyclical
encodings).

---

## 6. Preconditions (be honest about these)

1. **Volume.** With the 4 seed rows nothing learns. KGE/GNN want thousands of
   instances and edges — viable only once real invoice history flows.
2. **Context depth.** The graph is currently thin (items, clusters, receipts). The
   *interesting* context — merchant, VAT, vehicle — is still trapped in the
   `CheckoutData` JSON blob. **Module 0 part 2 (JSON extraction) is the real
   unlock**; it turns a sparse graph into one with enough signal to contextualize
   against. It is a hard prerequisite for Module 4.
3. **Leakage guard.** When training per-tenant, prevent the model from memorizing a
   single tenant's rows (roadmap Module 4 checklist).

---

## 7. One embedding, many tasks

The payoff of this approach: you train the entity encoder **once** and reuse the
embeddings across anomaly detection, recommendation, clustering, and retrieval.
That reusable, context-aware entity vector is the "contextualized model" you asked
about — and it's the bridge to the foundation-model fusion in
[`ml-foundation-models-architecture.md`](ml-foundation-models-architecture.md).
