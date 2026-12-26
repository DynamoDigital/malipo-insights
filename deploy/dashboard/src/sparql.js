// SPARQL client — now routed through the authenticated gateway.
// The dashboard reads data via GET /graph (the gateway owns the query and scopes
// it to the signed-in user); it never sends raw SPARQL. The JWT goes as a Bearer
// token; a 401 clears it so the app returns to login.

import { apiBase, getToken, logout } from './auth.js';

export function getEndpoint() {
  return `${apiBase()}/graph`;
}

// Thrown on 401 so callers (App) can drop back to the login screen.
export class AuthError extends Error {}

// Maps sparql-results+json bindings -> array of plain objects (type info dropped).
function mapBindings(json) {
  const bindings = json?.results?.bindings ?? [];
  return bindings.map((b) =>
    Object.fromEntries(Object.entries(b).map(([k, v]) => [k, v.value])),
  );
}

async function handle(res) {
  if (res.status === 401) {
    logout();
    throw new AuthError('Session expired — please sign in again.');
  }
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`${res.status} ${res.statusText}: ${text.slice(0, 300)}`);
  }
  return mapBindings(await res.json());
}

// Fetch the (scope-enforced) graph dataset for the current user.
export async function fetchGraph() {
  const token = getToken();
  const res = await fetch(getEndpoint(), {
    headers: {
      Accept: 'application/sparql-results+json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  return handle(res);
}

// Fetch the k-anonymized cross-tenant benchmark (JSON, not SPARQL results).
// Returns { k, scope, admin, rows: [...] } — see the gateway's benchmark.py.
export async function fetchBenchmark() {
  const token = getToken();
  const res = await fetch(`${apiBase()}/benchmark`, {
    headers: {
      Accept: 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
  });
  if (res.status === 401) {
    logout();
    throw new AuthError('Session expired — please sign in again.');
  }
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`${res.status} ${res.statusText}: ${text.slice(0, 300)}`);
  }
  return res.json();
}
