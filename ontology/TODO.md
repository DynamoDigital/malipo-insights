# Ontology — Deferred TODO

## TODO-1: Switch the ontology base namespace to a real Malipo/LDC domain

**Status:** deferred — waiting on the correct production domain(s).

**Current placeholder:** `http://example.org/ontology/malipo-insights#` (prefix `:`)
used across:
- `ontology/malipo-insights.tbox.ttl` (schema / T-Box)
- `ontology/malipo-insights.reference.abox.ttl` (Tier-2 reference / SKOS)
- `ontology/malipo-insights.examples.abox.ttl` (worked-example fixture)
- `ontology/mappings/malipo-r2rml.ttl` (Tier-3 virtual mapping — also update the `rr:template` IRIs)

**What needs to happen:** replace the placeholder base URI with the real one
(e.g. `https://malipo.example/ontology/malipo-insights#` or an LDC-owned URI)
in the `@prefix :` line of **both** files. Because every local term is written
with the `:` prefix, only the single `@prefix :` declaration in each file has
to change — no term-by-term edits.

**How to trigger it (future):** just tell me, e.g.

> "Rename the ontology namespace to `https://<your-domain>/ontology/malipo-insights#`"

I will rewrite the `@prefix :` line in both `.ttl` files, re-validate the
Turtle, and update the `malipo-ontology-namespace` project memory so all
future `folder-ontology` runs on related Malipo folders reuse the new base URI
(keeping every ontology mergeable). No other manual step is needed on your end.
