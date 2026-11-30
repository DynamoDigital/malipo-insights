#!/usr/bin/env bash
# Smoke test for Module 0, part 1 — verifies the virtual KG returns live rows.
# Usage: ./smoke-test.sh [endpoint]   (default http://localhost:8080/sparql)
set -euo pipefail

ENDPOINT="${1:-http://localhost:8080/sparql}"

read -r -d '' QUERY <<'SPARQL' || true
PREFIX : <http://example.org/ontology/malipo-insights#>
SELECT ?item ?price ?clusterCode WHERE {
  ?item a :LineItem ;
        :hasUnitPrice ?price ;
        :assignedToCluster [ :hasClusterCode ?clusterCode ] .
}
LIMIT 20
SPARQL

echo "Querying ${ENDPOINT} ..."
curl -sS -X POST "$ENDPOINT" \
  -H "Accept: application/sparql-results+json" \
  --data-urlencode "query=${QUERY}" \
| { python3 -m json.tool 2>/dev/null || cat; }

echo
echo "If you see result bindings above, Module 0 part 1 is DONE."
echo "If 'results.bindings' is empty, the endpoint is up but the DB has no ClusterItems yet."
