// Reference only. The canonical graph query now lives SERVER-SIDE in the gateway
// (deploy/gateway/app/scope.py), which scopes it per signed-in user and serves it
// at GET /graph. The dashboard no longer sends SPARQL. This copy is kept for
// documentation / local experiments; keep it in sync with scope.py if you edit it.

export const PREFIX = `PREFIX : <http://example.org/ontology/malipo-insights#>`;

// One fetch for the whole app: every line item with its cluster, price, name,
// checkout date, parent receipt, and (Phase 2) the receipt's merchant and vehicle.
// The graph is small, so we derive the node-link graph AND the chart datasets from
// this single result.
export const GRAPH_QUERY = `${PREFIX}
SELECT ?item ?itemName ?price ?date ?cluster ?clusterCode ?receipt
       ?party ?partyName ?vehicle ?vehicleReg WHERE {
  ?item a :LineItem ;
        :hasItemName ?itemName ;
        :hasUnitPrice ?price ;
        :assignedToCluster ?cluster .
  ?cluster :hasClusterCode ?clusterCode .
  OPTIONAL { ?item :hasCheckoutDate ?date . }
  OPTIONAL {
    ?receipt :hasLineItem ?item .
    OPTIONAL { ?receipt :hasBiller ?party . ?party :hasPartyName ?partyName . }
    OPTIONAL { ?receipt :concernsVehicle ?vehicle . ?vehicle :hasRegistrationNumber ?vehicleReg . }
  }
}
ORDER BY ?clusterCode ?itemName`;
