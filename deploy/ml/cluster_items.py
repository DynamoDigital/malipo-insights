#!/usr/bin/env python3
"""Malipo Insights — item-clustering ML loop.

Reads ``checkout_items``, groups them into clusters by the similarity of the
item *name*, computes a reference price per cluster, flags per-item price
anomalies, and writes everything back to MariaDB as the ``clusters`` /
``item_clusters`` / ``anomalies`` tables. Ontop maps those to
``:Cluster`` / ``:assignedToCluster`` / ``:Anomaly`` / ``:hasAnomaly`` so the
knowledge graph (and the dashboard through it) lights up with clusters and
price flags.

Method
------
1. Normalize the name (lowercase; drop punctuation, standalone numbers and
   month tokens) so "Loan repayment for Jan 2024" and "LOAN REPAYMENT" collapse.
2. Cluster the *distinct* normalized names (a few hundred, not thousands) with
   TF-IDF features (word 1–2 grams ∪ char 3–5 grams) and agglomerative
   clustering (cosine distance, average linkage, a distance threshold — so the
   number of clusters is discovered, not fixed). This groups morphological
   variants ("loan repayment" / "loan payment" / "loan monthly installment")
   with no model download.
3. Every item inherits its name's cluster.
4. Per cluster: item count, mean & median unit price, and IQR price fences.
5. Flag an item as a price anomaly (code 1001) when its unit price falls
   outside its cluster's IQR fences, in a cluster big enough to trust.

NOTE — embeddings fallback (evaluate first, swap only if needed)
----------------------------------------------------------------
TF-IDF groups by *spelling*, so it will NOT merge semantically-related but
textually-different names (e.g. "donation" vs "contribution"). If evaluation
shows that matters, replace :func:`vectorize` with sentence-embeddings
(e.g. ``sentence-transformers`` ``all-MiniLM-L6-v2``) feeding the SAME
agglomerative step — the normalization, stats, anomaly and write-back stages
are unchanged. See README.md.

The job is idempotent: it drops and rebuilds its three output tables each run,
so re-running re-clusters from scratch. It is the only writer of these tables.
"""
from __future__ import annotations

import os
import re
import sys
from datetime import datetime, timezone

import numpy as np
from scipy.sparse import hstack
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy import create_engine, text

# ── Tunables (overridable via env) ───────────────────────────────────────────
# Agglomerative cosine-distance cut: lower = more, tighter clusters.
DISTANCE_THRESHOLD = float(os.getenv("CLUSTER_DISTANCE_THRESHOLD", "0.55"))
# Don't flag anomalies in clusters smaller than this (too little signal).
MIN_CLUSTER_FOR_ANOMALY = int(os.getenv("ANOMALY_MIN_CLUSTER", "8"))
# IQR fence multiplier (Tukey's k; 1.5 = standard, 3.0 = only extreme).
IQR_K = float(os.getenv("ANOMALY_IQR_K", "1.5"))

METHOD = "tfidf-agglomerative"
ANOMALY_CODE = "1001"  # annex: 1001 = Price anomaly

_MONTHS = (
    r"jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|"
    r"january|february|march|april|june|july|august|september|october|"
    r"november|december"
)
_RE_MONTH = re.compile(rf"\b({_MONTHS})\b")
_RE_NUM = re.compile(r"\b\d+\b")
_RE_PUNCT = re.compile(r"[^a-z0-9\s]")
_RE_WS = re.compile(r"\s+")


def normalize(name: str | None) -> str:
    """Canonicalize an item name for grouping (see module docstring step 1)."""
    s = (name or "").lower().strip()
    s = _RE_PUNCT.sub(" ", s)
    s = _RE_MONTH.sub(" ", s)
    s = _RE_NUM.sub(" ", s)
    s = _RE_WS.sub(" ", s).strip()
    return s


def db_engine():
    host = os.getenv("DB_HOST", "db")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "malipo")
    user = os.getenv("DB_USER", "ontop")
    pwd = os.getenv("DB_PASSWORD", "ontoppass")
    url = f"mysql+pymysql://{user}:{pwd}@{host}:{port}/{name}?charset=utf8mb4"
    return create_engine(url, pool_pre_ping=True, future=True)


def vectorize(texts: list[str]):
    """TF-IDF features: word 1–2 grams ∪ char_wb 3–5 grams, L2-normalized.

    Char n-grams catch morphological variants and typos; word n-grams keep
    whole-token meaning. To evaluate embeddings instead, return an L2-normalized
    embedding matrix here (see the module docstring)."""
    word = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1)
    char = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
    return hstack([word.fit_transform(texts), char.fit_transform(texts)]).tocsr()


def cluster_names(norm_names: list[str]) -> dict[str, int]:
    """Cluster distinct normalized names → {normalized_name: cluster_code}.

    Singletons (names that share no features, or an empty normalized string)
    each land in their own cluster, which is correct — they are their own group.
    """
    uniq = sorted({n for n in norm_names if n})
    if not uniq:
        return {}
    if len(uniq) == 1:
        return {uniq[0]: 0}

    x = vectorize(uniq)
    # Cosine distance = 1 - cosine similarity; average linkage with a threshold
    # so the cluster count is discovered from the data.
    model = AgglomerativeClustering(
        n_clusters=None,
        metric="cosine",
        linkage="average",
        distance_threshold=DISTANCE_THRESHOLD,
    )
    labels = model.fit_predict(x.toarray())
    return {name: int(lab) for name, lab in zip(uniq, labels)}


def main() -> int:
    eng = db_engine()
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    with eng.connect() as conn:
        rows = conn.execute(
            text(
                "SELECT checkout_item_id, name, unit_price "
                "FROM checkout_items"
            )
        ).fetchall()

    if not rows:
        print("No checkout_items found — nothing to cluster.", file=sys.stderr)
        return 1

    item_ids = [r[0] for r in rows]
    raw_names = [r[1] or "" for r in rows]
    prices = [float(r[2]) if r[2] is not None else None for r in rows]
    norm = [normalize(n) for n in raw_names]
    # Fall back to the raw (lowercased) name when normalization empties it, so
    # all-numeric names ("2024", "001") still cluster by their literal text.
    norm = [n if n else raw.lower().strip() for n, raw in zip(norm, raw_names)]

    print(
        f"Loaded {len(rows)} items, "
        f"{len(set(raw_names))} distinct raw names, "
        f"{len(set(norm))} normalized groups."
    )

    name_to_cluster = cluster_names(norm)
    # Any normalized name not placed (shouldn't happen) → its own new cluster.
    next_code = (max(name_to_cluster.values()) + 1) if name_to_cluster else 0
    for n in norm:
        if n not in name_to_cluster:
            name_to_cluster[n] = next_code
            next_code += 1

    item_cluster = [name_to_cluster[n] for n in norm]
    n_clusters = len(set(item_cluster))
    print(
        f"Clustered into {n_clusters} clusters "
        f"(distance_threshold={DISTANCE_THRESHOLD})."
    )

    # ── Per-cluster aggregates ────────────────────────────────────────────────
    by_cluster: dict[int, dict] = {}
    for code, raw, nm, price in zip(item_cluster, raw_names, norm, prices):
        c = by_cluster.setdefault(
            code, {"names": [], "norm": [], "prices": []}
        )
        c["names"].append(raw)
        c["norm"].append(nm)
        if price is not None and price > 0:
            c["prices"].append(price)

    cluster_rows = []
    fences: dict[int, tuple[float, float] | None] = {}
    for code, c in by_cluster.items():
        # Label = most frequent raw name in the cluster (human-readable).
        label = max(set(c["names"]), key=c["names"].count)[:128] or None
        pr = np.array(c["prices"], dtype=float)
        avg = float(np.mean(pr)) if pr.size else None
        med = float(np.median(pr)) if pr.size else None
        lo = hi = None
        if pr.size >= MIN_CLUSTER_FOR_ANOMALY:
            q1, q3 = np.percentile(pr, [25, 75])
            iqr = q3 - q1
            if iqr > 0:
                lo = float(q1 - IQR_K * iqr)
                hi = float(q3 + IQR_K * iqr)
                fences[code] = (lo, hi)
        cluster_rows.append(
            {
                "cluster_code": code,
                "is_active": 1,
                "label": label,
                "method": METHOD,
                "item_count": len(c["names"]),
                "avg_price": round(avg, 2) if avg is not None else None,
                "median_price": round(med, 2) if med is not None else None,
                "price_lo": round(lo, 2) if lo is not None else None,
                "price_hi": round(hi, 2) if hi is not None else None,
            }
        )

    # ── Per-item cluster assignment + anomaly flags ───────────────────────────
    item_rows = []
    anomaly_rows = []
    for iid, code, price in zip(item_ids, item_cluster, prices):
        item_rows.append(
            {"checkout_item_id": iid, "cluster_code": code, "clustered_at": now}
        )
        fence = fences.get(code)
        if fence and price is not None and price > 0:
            lo, hi = fence
            side = None
            if price > hi:
                side = "high"
            elif price < lo:
                side = "low"
            if side:
                anomaly_rows.append(
                    {
                        "anomaly_id": f"{iid}-{ANOMALY_CODE}",
                        "checkout_item_id": iid,
                        "anomaly_code": ANOMALY_CODE,
                        "anomaly_description": f"Price anomaly ({side})",
                        "detail": (
                            f"unit_price {price:.2f} vs cluster IQR fence "
                            f"[{lo:.2f}, {hi:.2f}]"
                        )[:255],
                        "detected_at": now,
                    }
                )

    print(
        f"Price fences on {len(fences)} clusters "
        f"(>= {MIN_CLUSTER_FOR_ANOMALY} priced items); "
        f"flagged {len(anomaly_rows)} price anomalies."
    )

    write_back(eng, cluster_rows, item_rows, anomaly_rows)
    print("Write-back complete.")
    return 0


# ── Output schema (the ML loop owns these tables; rebuilt every run) ──────────
_DDL = {
    "clusters": """
        CREATE TABLE clusters (
          cluster_code INT           NOT NULL,
          is_active    TINYINT(1)    NOT NULL DEFAULT 1,
          label        VARCHAR(128)  NULL,
          method       VARCHAR(32)   NULL,
          item_count   INT           NULL,
          avg_price    DECIMAL(18,2) NULL,
          median_price DECIMAL(18,2) NULL,
          price_lo     DECIMAL(18,2) NULL,
          price_hi     DECIMAL(18,2) NULL,
          PRIMARY KEY (cluster_code)
        )
    """,
    "item_clusters": """
        CREATE TABLE item_clusters (
          checkout_item_id VARCHAR(64) NOT NULL,
          cluster_code     INT         NOT NULL,
          clustered_at     DATETIME    NULL,
          PRIMARY KEY (checkout_item_id),
          KEY ix_itemclusters_cluster (cluster_code)
        )
    """,
    "anomalies": """
        CREATE TABLE anomalies (
          anomaly_id          VARCHAR(80)  NOT NULL,
          checkout_item_id    VARCHAR(64)  NOT NULL,
          anomaly_code        VARCHAR(8)   NOT NULL,
          anomaly_description VARCHAR(128) NULL,
          detail              VARCHAR(255) NULL,
          detected_at         DATETIME     NULL,
          PRIMARY KEY (anomaly_id),
          KEY ix_anomaly_item (checkout_item_id)
        )
    """,
}


def write_back(eng, cluster_rows, item_rows, anomaly_rows):
    with eng.begin() as conn:
        # Rebuild from scratch — idempotent. DROP in FK-safe order isn't needed
        # (no FKs reference these derived tables).
        for tbl in ("anomalies", "item_clusters", "clusters"):
            conn.execute(text(f"DROP TABLE IF EXISTS {tbl}"))
        for tbl in ("clusters", "item_clusters", "anomalies"):
            conn.execute(text(_DDL[tbl]))

        if cluster_rows:
            conn.execute(
                text(
                    "INSERT INTO clusters "
                    "(cluster_code, is_active, label, method, item_count, "
                    " avg_price, median_price, price_lo, price_hi) VALUES "
                    "(:cluster_code, :is_active, :label, :method, :item_count, "
                    " :avg_price, :median_price, :price_lo, :price_hi)"
                ),
                cluster_rows,
            )
        if item_rows:
            conn.execute(
                text(
                    "INSERT INTO item_clusters "
                    "(checkout_item_id, cluster_code, clustered_at) VALUES "
                    "(:checkout_item_id, :cluster_code, :clustered_at)"
                ),
                item_rows,
            )
        if anomaly_rows:
            conn.execute(
                text(
                    "INSERT INTO anomalies "
                    "(anomaly_id, checkout_item_id, anomaly_code, "
                    " anomaly_description, detail, detected_at) VALUES "
                    "(:anomaly_id, :checkout_item_id, :anomaly_code, "
                    " :anomaly_description, :detail, :detected_at)"
                ),
                anomaly_rows,
            )


if __name__ == "__main__":
    raise SystemExit(main())
