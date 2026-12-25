// Transform the gateway's /graph rows into an AGGREGATED, drill-down Cytoscape
// graph and the chart datasets. One row per line item (or per checkout with none),
// with fields: checkout, title, tenant, domain, theme, payee, billerType, item,
// itemName, price, qty, date.
//
// Graph hierarchy: Tenant -> Theme -> Payee -> Checkout -> LineItem.
// We use `pid` (NOT cytoscape's reserved `parent`) for our own drill-down pointer.

import { NODE_TYPES, NODE_LEVEL } from './theme.js';

const localName = (iri) => (iri ? iri.split('#').pop() : iri);
const num = (v, d = 0) => {
  const n = parseFloat(v);
  return Number.isFinite(n) ? n : d;
};
const sum = (a) => a.reduce((x, y) => x + y, 0);
const round2 = (n) => Math.round(n * 100) / 100;

// Human labels for the raw domain-theme codes.
const THEME_LABELS = {
  CHAMA: 'Chama / Circle',
  LENDING: 'Lending',
  FUNDRAISING: 'Fundraising / Harambee',
  MERCHANT: 'Merchant / Retail',
  EVENTS: 'Events / Experiences',
  INSURANCE: 'Insurance',
  OTHER: 'Other',
};
const prettyTheme = (code) => THEME_LABELS[code] || titleCase(code || 'Other');
// CHAMA_CONTRIBUTION -> "Chama contribution"
const prettyDomain = (code) =>
  code ? titleCase(code.replace(/_/g, ' ').toLowerCase()) : '(none)';
function titleCase(s) {
  if (!s) return s;
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function buildAggregateGraph(rows) {
  const nodes = new Map(); // id -> { data }
  const edges = new Map();
  // rolling metrics per node id
  const checkoutsOf = new Map(); // id -> Set(checkoutId)
  const valueOf = new Map(); // id -> number
  const itemsOf = new Map(); // id -> count
  const anomaliesOf = new Map(); // id -> count of flagged items in subtree

  const ensure = (id, type, label, pid, extra = {}) => {
    if (!nodes.has(id)) {
      nodes.set(id, {
        data: { id, type, label, pid: pid ?? null, level: NODE_LEVEL[type], ...extra },
      });
      checkoutsOf.set(id, new Set());
      valueOf.set(id, 0);
      itemsOf.set(id, 0);
    }
    return id;
  };
  const edge = (source, target) => {
    const id = `${source}>${target}`;
    if (!edges.has(id)) edges.set(id, { data: { id, source, target, rel: 'contains' } });
  };
  const bump = (id, checkoutId, value, isItem) => {
    if (checkoutId) checkoutsOf.get(id).add(checkoutId);
    valueOf.set(id, valueOf.get(id) + value);
    if (isItem) itemsOf.set(id, itemsOf.get(id) + 1);
  };

  for (const r of rows) {
    const tenant = r.tenant || '(unknown)';
    const theme = prettyTheme(r.theme);
    const payeeId = r.payee || '(no payee)';
    const billerType = r.billerType || '';
    const checkoutId = localName(r.checkout);
    const itemId = r.item ? localName(r.item) : null;
    const value = num(r.price) * (num(r.qty, 1) || 1);

    const tId = ensure(`t:${tenant}`, 'Tenant', tenant, null, { tenant });
    const thId = ensure(`th:${tenant}::${theme}`, 'Theme', theme, tId, { theme });
    const payeeLabel = billerType ? `${payeeId} · ${billerType.toLowerCase()}` : payeeId;
    const pId = ensure(`p:${tenant}::${theme}::${payeeId}`, 'Payee', payeeLabel, thId, {
      payeeId,
      billerType,
    });
    const cId = ensure(`c:${checkoutId}`, 'Checkout', r.title || checkoutId, pId, {
      title: r.title || null,
      domain: prettyDomain(r.domain),
      theme,
      tenant,
      payeeId,
    });
    edge(tId, thId);
    edge(thId, pId);
    edge(pId, cId);

    for (const id of [tId, thId, pId, cId]) bump(id, checkoutId, value, false);

    if (itemId) {
      const anomaly = !!(r.anomalyCode || r.anomalyDesc);
      const iId = ensure(`i:${itemId}`, 'LineItem', r.itemName || itemId, cId, {
        price: r.price != null ? num(r.price) : null,
        qty: r.qty != null ? num(r.qty, 1) : null,
        date: r.date ?? null,
        checkout: cId,
        cluster: r.clusterLabel || null,
        clusterAvg: r.clusterAvg != null ? num(r.clusterAvg) : null,
        anomaly,
        anomalyDesc: r.anomalyDesc || null,
      });
      edge(cId, iId);
      bump(iId, checkoutId, value, false);
      for (const id of [tId, thId, pId, cId]) itemsOf.set(id, itemsOf.get(id) + 1);
      // propagate an anomaly up so ancestors can badge a flagged subtree
      if (anomaly) for (const id of [cId, pId, thId, tId]) anomaliesOf.set(id, (anomaliesOf.get(id) || 0) + 1);
    }
  }

  // fold metrics onto node data
  for (const [id, el] of nodes) {
    el.data.nCheckouts = checkoutsOf.get(id).size;
    el.data.value = round2(valueOf.get(id));
    el.data.nItems = itemsOf.get(id);
    el.data.nAnomalies = anomaliesOf.get(id) || 0;
  }

  return {
    elements: [...nodes.values(), ...edges.values()],
    counts: countByType([...nodes.values()]),
  };
}

function countByType(nodeEls) {
  const c = {};
  for (const t of Object.keys(NODE_TYPES)) c[t] = 0;
  for (const n of nodeEls) c[n.data.type] = (c[n.data.type] ?? 0) + 1;
  return c;
}

// ── Chart datasets ──────────────────────────────────────────────────────────

// distinct-checkout count + total value, grouped by a row field.
function groupBy(rows, key) {
  const m = new Map();
  for (const r of rows) {
    const k = r[key] || (key === 'theme' ? 'Other' : '(none)');
    if (!m.has(k)) m.set(k, { checkouts: new Set(), value: 0 });
    const g = m.get(k);
    g.checkouts.add(r.checkout);
    g.value += num(r.price) * (num(r.qty, 1) || 1);
  }
  return m;
}

export function byTheme(rows) {
  return [...groupBy(rows, 'theme').entries()]
    .map(([theme, g]) => ({ theme: prettyTheme(theme === '(none)' ? 'OTHER' : theme), checkouts: g.checkouts.size, value: round2(g.value) }))
    .sort((a, b) => b.checkouts - a.checkouts);
}

export function byDomain(rows) {
  return [...groupBy(rows, 'domain').entries()]
    .map(([domain, g]) => ({ domain: prettyDomain(domain === '(none)' ? null : domain), checkouts: g.checkouts.size }))
    .sort((a, b) => b.checkouts - a.checkouts);
}

export function topPayees(rows, limit = 12) {
  const m = new Map();
  for (const r of rows) {
    const k = r.payee || '(no payee)';
    if (!m.has(k)) m.set(k, { checkouts: new Set(), value: 0, billerType: r.billerType || '' });
    const g = m.get(k);
    g.checkouts.add(r.checkout);
    g.value += num(r.price) * (num(r.qty, 1) || 1);
  }
  return [...m.entries()]
    .map(([payee, g]) => ({
      payee: g.billerType ? `${payee} (${g.billerType.toLowerCase()})` : payee,
      checkouts: g.checkouts.size,
      value: round2(g.value),
    }))
    .sort((a, b) => b.checkouts - a.checkouts)
    .slice(0, limit);
}

// activity over time: distinct checkouts per month (from line-item date).
export function activityByMonth(rows) {
  const m = new Map();
  for (const r of rows) {
    if (!r.date) continue;
    const month = r.date.slice(0, 7); // YYYY-MM
    if (!m.has(month)) m.set(month, new Set());
    m.get(month).add(r.checkout);
  }
  return [...m.entries()]
    .map(([month, s]) => ({ month, checkouts: s.size }))
    .sort((a, b) => a.month.localeCompare(b.month));
}

// ── ML loop (clusters + anomalies) ────────────────────────────────────────────

// Top item clusters by number of items, with the cluster's reference (average)
// price and how many of its items were flagged as price anomalies. Dedupes by
// line-item IRI so an item is counted once.
export function topClusters(rows, limit = 12) {
  const m = new Map();
  const seen = new Set();
  for (const r of rows) {
    if (!r.item || !r.clusterLabel) continue;
    if (seen.has(r.item)) continue;
    seen.add(r.item);
    const k = r.clusterLabel;
    if (!m.has(k)) m.set(k, { items: 0, anomalies: 0, avg: num(r.clusterAvg) });
    const g = m.get(k);
    g.items += 1;
    if (r.anomalyCode || r.anomalyDesc) g.anomalies += 1;
  }
  return [...m.entries()]
    .map(([cluster, g]) => ({
      cluster,
      items: g.items,
      normal: g.items - g.anomalies,
      anomalies: g.anomalies,
      avgPrice: round2(g.avg),
    }))
    .sort((a, b) => b.items - a.items)
    .slice(0, limit);
}

// Total count of flagged line items (unique), for the anomaly stat/badge.
export function anomalyCount(rows) {
  const seen = new Set();
  for (const r of rows) {
    if (r.item && (r.anomalyCode || r.anomalyDesc)) seen.add(r.item);
  }
  return seen.size;
}
