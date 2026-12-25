"""Server-owned graph query + per-tenant scope enforcement.

The dashboard never sends SPARQL for scoped data — it calls /graph and the
gateway builds the query here. That is what makes scoping bypass-proof: a user
cannot craft a query that reads outside their scope, because they don't supply
the query at all.

Scoping is driven by settings (see config.py):
  - scope_mode = none    -> no restriction (single-tenant).
  - scope_mode = tenant  -> restrict to checkouts whose tenant matches the user's
                            assigned value (checkouts.tenant, via :belongsToTenant
                            -> :hasTenantId). This is the real data's scope boundary.
  - scope_mode = biller  -> legacy: scope by the payee/biller id instead.

Admins (role == "admin") always bypass scoping and see everything — including the
system/wildcard tenant "*", which is therefore admin-only.
"""
from .config import settings
from .db import AppUser

PREFIX = (
    "PREFIX : <http://example.org/ontology/malipo-insights#>\n"
    "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n"
    "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>"
)

# One row per line item (or per checkout when it has none), decorated with its
# checkout, business domain/theme, payee and owning tenant, plus the ML loop's
# cluster (label + reference price) and any price-anomaly flag.
_SELECT = (
    "SELECT ?checkout ?title ?tenant ?domain ?theme ?payee ?billerType\n"
    "       ?item ?itemName ?price ?qty ?date\n"
    "       ?cluster ?clusterLabel ?clusterAvg ?anomalyCode ?anomalyDesc WHERE {\n"
    "  ?checkout a :Checkout ;\n"
    "            :belongsToTenant ?__t .\n"
    "  ?__t :hasTenantId ?tenant .\n"
    "  OPTIONAL { ?checkout :hasTitle ?title }\n"
    "  OPTIONAL { ?checkout :hasTransactionDomainCode ?domain }\n"
    "  OPTIONAL { ?checkout :hasDomainThemeCode ?theme }\n"
    "  OPTIONAL { ?checkout :hasBiller ?__p .\n"
    "             OPTIONAL { ?__p :hasBillerId ?payee }\n"
    "             OPTIONAL { ?__p :hasBillerType ?billerType } }\n"
    "  OPTIONAL { ?checkout :hasLineItem ?item .\n"
    "             OPTIONAL { ?item :hasItemName ?itemName }\n"
    "             OPTIONAL { ?item :hasUnitPrice ?price }\n"
    "             OPTIONAL { ?item :hasQuantity ?qty }\n"
    "             OPTIONAL { ?item :hasCheckoutDate ?date }\n"
    "             OPTIONAL { ?item :assignedToCluster ?cluster .\n"
    "                        OPTIONAL { ?cluster rdfs:label ?clusterLabel }\n"
    "                        OPTIONAL { ?cluster :hasAveragePrice ?clusterAvg } }\n"
    "             OPTIONAL { ?item :hasAnomaly ?__an .\n"
    "                        OPTIONAL { ?__an :hasAnomalyCode ?anomalyCode }\n"
    "                        OPTIONAL { ?__an :hasAnomalyDescription ?anomalyDesc } } }\n"
)
# Scoped: the scope hop is MANDATORY and filtered. NB SPARQL uses { } braces,
# so we substitute with str.replace, not str.format.
_SCOPE = (
    "  ?checkout __SUBJECT__ ?__scopeNode .\n"
    "  ?__scopeNode __PREDICATE__ ?__scope .\n"
    '  FILTER(STR(?__scope) = "__VALUE__")\n'
)
_TAIL = "}\nORDER BY ?tenant ?checkout ?itemName"


def _escape_literal(value: str) -> str:
    """Escape a value for safe inclusion inside a double-quoted SPARQL literal."""
    return (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


class NoScopeAssigned(Exception):
    """Raised when scoping is on but the user has no scope value (and isn't admin)."""


def build_graph_query(user: AppUser) -> str:
    """Return the SPARQL the gateway runs for this user.

    - Admins and scope_mode="none": the full, unrestricted query.
    - Otherwise: restricted to the user's assigned scope value. Raises
      NoScopeAssigned if the user has none (fail closed — never leak all data).
    """
    unscoped = settings.scope_mode == "none" or user.role == "admin"
    if unscoped:
        return f"{PREFIX}\n{_SELECT}{_TAIL}"

    if not user.tenant_id:
        raise NoScopeAssigned()

    scope = (
        _SCOPE.replace("__SUBJECT__", settings.scope_subject)
        .replace("__PREDICATE__", settings.scope_predicate)
        .replace("__VALUE__", _escape_literal(user.tenant_id))
    )
    return f"{PREFIX}\n{_SELECT}{scope}{_TAIL}"
