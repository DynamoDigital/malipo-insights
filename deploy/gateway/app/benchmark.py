"""Cross-tenant price/volume benchmarks with k-anonymity.

A tenant wants to know how their per-cluster prices and volumes compare to the
rest of the platform — WITHOUT ever seeing another tenant's rows. This module
computes that comparison server-side and emits only aggregates that clear a
k-anonymity gate.

Privacy model (see settings.k_anon, default 5):
  - The peer aggregate for a cluster is computed over OTHER tenants only — the
    caller's own rows are always excluded from it.
  - A cluster's peer aggregate is released only if >= k DISTINCT other tenants
    contributed. Otherwise it is suppressed (the caller still sees their own
    numbers, but no peer comparison), so a caller can never isolate one peer.
  - The system/wildcard tenant "*" is never counted as a peer (it is the
    platform bucket, not a comparable merchant).

Why SQL, not SPARQL: k-anonymity needs COUNT(DISTINCT tenant) gating and an
exact median, which are clean over the relational tables but awkward through
Ontop. The endpoint is still server-owned (the caller supplies no query; their
tenant comes from the JWT) and never returns peer-level rows — only aggregates
that pass the gate. It reads the same tables Ontop maps (read-only).
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from sqlalchemy import text

from .config import settings
from .db import AppUser, engine

WILDCARD_TENANT = "*"

# Per-item rows for every cluster the caller participates in (all tenants, so we
# can split own vs peer in Python). Admins/unscoped get every cluster.
_SQL_SCOPED = text(
    """
    SELECT ic.cluster_code AS code, c.label AS label,
           co.tenant AS tenant, ci.checkout_id AS checkout_id,
           ci.unit_price AS price
    FROM item_clusters ic
    JOIN checkout_items ci ON ci.checkout_item_id = ic.checkout_item_id
    JOIN checkouts co      ON co.checkout_id      = ci.checkout_id
    JOIN clusters c        ON c.cluster_code      = ic.cluster_code
    WHERE ic.cluster_code IN (
        SELECT ic2.cluster_code
        FROM item_clusters ic2
        JOIN checkout_items ci2 ON ci2.checkout_item_id = ic2.checkout_item_id
        JOIN checkouts co2      ON co2.checkout_id       = ci2.checkout_id
        WHERE co2.tenant = :tenant
    )
    """
)
_SQL_ALL = text(
    """
    SELECT ic.cluster_code AS code, c.label AS label,
           co.tenant AS tenant, ci.checkout_id AS checkout_id,
           ci.unit_price AS price
    FROM item_clusters ic
    JOIN checkout_items ci ON ci.checkout_item_id = ic.checkout_item_id
    JOIN checkouts co      ON co.checkout_id      = ci.checkout_id
    JOIN clusters c        ON c.cluster_code      = ic.cluster_code
    """
)


class NoScopeAssigned(Exception):
    """Scoping is on but the caller has no tenant (and isn't admin)."""


@dataclass
class _Acc:
    label: str
    own_prices: list[float]
    own_checkouts: set
    peer_prices: list[float]
    peer_checkouts: set
    peer_tenants: set


def _stats(prices: list[float], checkouts: set) -> dict:
    priced = [p for p in prices if p is not None and p > 0]
    return {
        "items": len(prices),
        "checkouts": len(checkouts),
        "avgPrice": round(statistics.fmean(priced), 2) if priced else None,
        "medianPrice": round(statistics.median(priced), 2) if priced else None,
    }


def compute_benchmark(user: AppUser) -> dict:
    """Return the caller's per-cluster benchmark payload (k-anon enforced)."""
    unscoped = settings.scope_mode == "none" or user.role == "admin"
    k = settings.k_anon

    with engine.connect() as conn:
        if unscoped:
            rows = conn.execute(_SQL_ALL).mappings().all()
            tenant = None
        else:
            if not user.tenant_id or user.tenant_id == WILDCARD_TENANT:
                # "*" is the admin-only system bucket, not a real scoped tenant.
                if user.tenant_id != WILDCARD_TENANT:
                    raise NoScopeAssigned()
                rows = conn.execute(_SQL_ALL).mappings().all()
                unscoped = True
                tenant = None
            else:
                tenant = user.tenant_id
                rows = conn.execute(_SQL_SCOPED, {"tenant": tenant}).mappings().all()

    # ── Admin / unscoped: a global per-cluster table, no suppression ──────────
    if unscoped:
        acc: dict[int, dict] = {}
        for r in rows:
            if r["tenant"] == WILDCARD_TENANT:
                continue
            a = acc.setdefault(
                r["code"], {"label": r["label"], "prices": [], "checkouts": set(), "tenants": set()}
            )
            a["prices"].append(float(r["price"]) if r["price"] is not None else None)
            a["checkouts"].add(r["checkout_id"])
            a["tenants"].add(r["tenant"])
        out = []
        for code, a in acc.items():
            s = _stats(a["prices"], a["checkouts"])
            out.append(
                {
                    "cluster": a["label"] or f"cluster {code}",
                    "clusterCode": code,
                    "global": {**s, "tenants": len(a["tenants"])},
                    "suppressed": False,
                }
            )
        out.sort(key=lambda x: x["global"]["items"], reverse=True)
        return {"k": k, "scope": None, "admin": True, "rows": out}

    # ── Scoped tenant: own vs peer, peers exclude self + wildcard ─────────────
    acc: dict[int, _Acc] = {}
    for r in rows:
        a = acc.get(r["code"])
        if a is None:
            a = _Acc(r["label"], [], set(), [], set(), set())
            acc[r["code"]] = a
        price = float(r["price"]) if r["price"] is not None else None
        if r["tenant"] == tenant:
            a.own_prices.append(price)
            a.own_checkouts.add(r["checkout_id"])
        elif r["tenant"] != WILDCARD_TENANT:
            a.peer_prices.append(price)
            a.peer_checkouts.add(r["checkout_id"])
            a.peer_tenants.add(r["tenant"])

    out = []
    for code, a in acc.items():
        if not a.own_prices:  # caller doesn't actually have items here
            continue
        own = _stats(a.own_prices, a.own_checkouts)
        peer_tenant_n = len(a.peer_tenants)
        row = {
            "cluster": a.label or f"cluster {code}",
            "clusterCode": code,
            "own": own,
            "peerTenants": peer_tenant_n,
        }
        if peer_tenant_n >= k:
            peer = _stats(a.peer_prices, a.peer_checkouts)
            peer["tenants"] = peer_tenant_n
            row["peer"] = peer
            row["suppressed"] = False
            if own["avgPrice"] is not None and peer["avgPrice"]:
                row["avgDeltaPct"] = round(
                    (own["avgPrice"] - peer["avgPrice"]) / peer["avgPrice"] * 100, 1
                )
        else:
            row["peer"] = None
            row["suppressed"] = True
            row["reason"] = f"only {peer_tenant_n} peer tenant(s); need {k}"
        out.append(row)

    out.sort(key=lambda x: x["own"]["items"], reverse=True)
    return {"k": k, "scope": tenant, "admin": False, "rows": out}
