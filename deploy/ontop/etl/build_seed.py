#!/usr/bin/env python3
"""ETL: real Malipo checkout export (CSV) -> normalized seed SQL for MariaDB.

Reads data/checkouts_with_items.csv and emits deploy/ontop/init-db/02_data.sql:
two clean relational tables (`checkouts`, `checkout_items`) that Ontop maps
through the ontology. Keeps the raw additional_data but also extracts the single
primary context reference (loanId / policyId / fundraiserPledgeId / reservationId
/ circleId / merchantId ...) into context_type + context_ref columns so the R2RML
can emit typed stub links without any JSON functions (MariaDB 10.4 has no
JSON_TABLE).

Run from the repo root:  python3 -I deploy/ontop/etl/build_seed.py
Regenerate whenever the source CSV changes. BOTH the source CSVs (data/) and the
generated 02_data.sql are gitignored — they contain customer PII (phone numbers,
payer names, addresses) and must NOT be pushed to the remote. Each deployment
regenerates the seed locally from its own copy of the export.
"""
import csv
import json
import os
import sys

csv.field_size_limit(10**7)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SRC = os.path.join(REPO, "data", "checkouts_with_items.csv")
OUT = os.path.join(REPO, "deploy", "ontop", "init-db", "02_data.sql")

# additional_data key -> (context_type, our stub link). First match wins, so order
# matters where a row carries several (e.g. reservationId beats experienceId).
CONTEXT_KEYS = [
    ("loanId", "loan"),
    ("policyId", "policy"),
    ("fundraiserPledgeId", "fundraiser_pledge"),
    ("reservationId", "reservation"),
    ("experienceId", "experience"),
    ("circleId", "circle"),
    ("merchantId", "merchant"),
    ("packageId", "package"),
    ("feeId", "fee"),
    ("feeCategoryIds", "fee"),
    ("tagId", "tag"),
]


def theme(domain: str) -> str:
    """Group the 12 transaction_domain codes into the 6 business lines."""
    d = domain or ""
    if d.startswith("CHAMA"):
        return "CHAMA"
    if "LOAN" in d:
        return "LENDING"
    if "FUNDRAISER" in d:
        return "FUNDRAISING"
    if "POLICY" in d or "LAST_EXPENSE" in d:
        return "INSURANCE"
    if "RESERVATION" in d or "EXPERIENCE" in d:
        return "EVENTS"
    if "MERCHANT" in d:
        return "MERCHANT"
    return "OTHER"


def context_of(additional_data: str):
    """(context_type, context_ref, payer_name) from the additional_data JSON."""
    ad = (additional_data or "").strip()
    if not ad:
        return None, None, None
    try:
        d = json.loads(ad)
    except Exception:
        return None, None, None
    if not isinstance(d, dict):
        return None, None, None
    payer = d.get("payerName")
    for key, ctype in CONTEXT_KEYS:
        if key in d and d[key] not in (None, ""):
            val = d[key]
            if isinstance(val, list):
                val = val[0] if val else None
            return ctype, (str(val) if val is not None else None), payer
    return None, None, payer


def q(val):
    """SQL literal: NULL for empty/None, else a single-quote-escaped string."""
    if val is None:
        return "NULL"
    s = str(val).strip()
    if s == "":
        return "NULL"
    return "'" + s.replace("\\", "\\\\").replace("'", "''") + "'"


def num(val):
    if val is None or str(val).strip() == "":
        return "NULL"
    try:
        return str(float(val))
    except Exception:
        return "NULL"


def dt(val):
    s = (val or "").strip()
    if not s:
        return "NULL"
    # trim fractional seconds the CSV sometimes carries ("... .000000")
    return "'" + s.split(".")[0].replace("\\", "\\\\").replace("'", "''") + "'"


def main():
    if not os.path.exists(SRC):
        sys.exit(f"source CSV not found: {SRC}")
    rows = list(csv.DictReader(open(SRC, newline="")))

    checkouts = []
    items = []
    seen_items = set()
    for r in rows:
        cid = r["checkout_id"].strip()
        if not cid:
            continue
        ctype, cref, payer = context_of(r["additional_data"])
        dom = r["transaction_domain"].strip()
        checkouts.append(
            "(" + ",".join([
                q(cid),
                q(r["id"]),
                q(r["tenant"]),
                q(r["biller_id"]),
                q(r["biller_type"]),
                q(dom),
                q(theme(dom)),
                q(r["checkout_type"]),
                q(r["checkout_audience"]),
                q(r["checkout_life_cycle"]),
                q(r["checkout_status"]),
                num(r["transaction_cost"]),
                q(r["transaction_ref"]),
                q(r["title"]),
                dt(r["created_on"]),
                q(ctype),
                q(cref),
                q(payer),
            ]) + ")"
        )
        try:
            item_list = json.loads(r["checkout_items"]) if r["checkout_items"].strip() else []
        except Exception:
            item_list = []
        for it in item_list:
            iid = str(it.get("checkout_item_id") or "").strip()
            if not iid or iid in seen_items:
                continue
            seen_items.add(iid)
            items.append(
                "(" + ",".join([
                    q(iid),
                    q(cid),
                    q(it.get("name")),
                    num(it.get("quantity")),
                    num(it.get("unit_price")),
                    num(it.get("sub_total")),
                    q(it.get("description")),
                    dt(it.get("created_on")),
                ]) + ")"
            )

    def batched_insert(table, cols, values, size=500):
        out = []
        for i in range(0, len(values), size):
            chunk = ",\n  ".join(values[i : i + size])
            out.append(f"INSERT INTO {table} ({cols}) VALUES\n  {chunk};")
        return "\n".join(out)

    with open(OUT, "w") as f:
        f.write("-- GENERATED by deploy/ontop/etl/build_seed.py — do not edit by hand.\n")
        f.write(f"-- Source: data/checkouts_with_items.csv  ({len(checkouts)} checkouts, {len(items)} items)\n")
        f.write("USE malipo;\n\n")
        f.write(batched_insert(
            "checkouts",
            "checkout_id, source_id, tenant, biller_id, biller_type, transaction_domain, "
            "domain_theme, checkout_type, checkout_audience, checkout_life_cycle, "
            "checkout_status, transaction_cost, transaction_ref, title, created_on, "
            "context_type, context_ref, payer_name",
            checkouts,
        ))
        f.write("\n\n")
        f.write(batched_insert(
            "checkout_items",
            "checkout_item_id, checkout_id, name, quantity, unit_price, sub_total, "
            "description, created_on",
            items,
        ))
        f.write("\n")

    print(f"wrote {OUT}: {len(checkouts)} checkouts, {len(items)} items")


if __name__ == "__main__":
    main()
