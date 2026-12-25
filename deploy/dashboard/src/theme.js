// Palette — values copied from the dataviz skill reference instance
// (references/palette.md). Categorical slots 1–3 (blue/orange/aqua) were
// validated all-pairs in both modes via scripts/validate_palette.js.
//
// Node-type identity (categorical slots + a SHAPE as CVD secondary encoding).
// The graph is an aggregated drill-down: Tenant -> Theme -> Payee, expand a payee
// to its Checkouts, a checkout to its LineItems.
//   Tenant   -> slot 1 blue    round-rectangle (the org / scope root)
//   Theme    -> slot 3 aqua     hexagon         (business-line hub)
//   Payee    -> slot 4 yellow   diamond         (the collecting party)
//   Checkout -> slot 2 orange   ellipse         (a transaction)
//   LineItem -> slot 5 magenta  ellipse (small)  (the leaf observation)

export const NODE_TYPES = {
  Tenant: { label: 'Tenant', light: '#257de0', dark: '#338ced', size: 60, shape: 'round-rectangle' },
  Theme: { label: 'Business line', light: '#00b894', dark: '#00a888', size: 48, shape: 'hexagon' },
  Payee: { label: 'Payee', light: '#f2a600', dark: '#d28e05', size: 38, shape: 'diamond' },
  Checkout: { label: 'Checkout', light: '#f47230', dark: '#e76624', size: 26, shape: 'ellipse' },
  LineItem: { label: 'Line item', light: '#ee7fac', dark: '#e24d8b', size: 18, shape: 'ellipse' },
};

// Level per type drives the drill-down (0 = always shown; deeper = needs its
// ancestor expanded).
export const NODE_LEVEL = { Tenant: 0, Theme: 1, Payee: 2, Checkout: 3, LineItem: 4 };

// Chart series roles. Spend-by-cluster + trend use the sequential blue;
// price band uses blue for the range with an orange accent for the item price.
export const CHART = {
  primary: '#257de0', // sequential blue 450
  primaryLight: '#9dc8f7', // blue 200 — range band fill
  accent: '#f47230', // orange — the item's own price marker
};

// Price-anomaly accent (a distinct, high-contrast red — not a categorical slot,
// reserved to mean "flagged"). Used for the graph ring and the anomaly chart/badge.
export const ANOMALY = '#d6336c';

// Chrome / ink (light surface — the graph canvas is white, matching the samples).
export const INK = {
  surface: '#ffffff',
  page: '#f9f9f9',
  textPrimary: '#191919',
  textSecondary: '#666666',
  grid: '#e7e7e7',
  baseline: '#c2c2c2',
  border: 'rgba(11,11,11,0.10)',
  edge: '#9aa4b2', // node-link edge color (recessive)
  edgeHi: '#257de0', // highlighted edge
};
