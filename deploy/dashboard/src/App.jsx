import { useEffect, useMemo, useState } from 'react';
import { fetchGraph, fetchBenchmark, getEndpoint, AuthError } from './sparql.js';
import { me, logout as doLogout } from './auth.js';
import { buildAggregateGraph, byTheme, topPayees, byDomain, activityByMonth, topClusters, anomalyCount } from './graph.js';
import Login from './components/Login.jsx';
import Toolbar from './components/Toolbar.jsx';
import Explorer from './components/Explorer.jsx';
import Legend from './components/Legend.jsx';
import DetailPanel from './components/DetailPanel.jsx';
import Charts from './components/Charts.jsx';
import Benchmarks from './components/Benchmarks.jsx';

export default function App() {
  const [authed, setAuthed] = useState(null); // null = checking, false = login, true = in
  const [user, setUser] = useState(null);

  useEffect(() => {
    me().then((u) => {
      setUser(u);
      setAuthed(!!u);
    });
  }, []);

  if (authed === null) {
    return <div className="status">Checking session…</div>;
  }
  if (!authed) {
    return (
      <Login
        onAuthed={async () => {
          setUser(await me());
          setAuthed(true);
        }}
      />
    );
  }

  return (
    <Dashboard
      user={user}
      onLogout={() => {
        doLogout();
        setUser(null);
        setAuthed(false);
      }}
    />
  );
}

// nodes shown by default: tenants + business lines (down to payees). Deeper levels
// (checkouts, line items) are revealed by clicking.
const defaultExpanded = (elements) =>
  new Set(
    elements.filter((e) => e.data.source == null && e.data.level <= 1).map((e) => e.data.id),
  );

function Dashboard({ user, onLogout }) {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const [search, setSearch] = useState('');
  const [expanded, setExpanded] = useState(() => new Set());
  const [selectedId, setSelectedId] = useState(null);
  const [resetKey, setResetKey] = useState(0);
  const [bench, setBench] = useState(null);

  useEffect(() => {
    let alive = true;
    fetchGraph()
      .then((r) => alive && (setRows(r), setLoading(false)))
      .catch((e) => {
        if (!alive) return;
        if (e instanceof AuthError) return onLogout();
        setError(e.message);
        setLoading(false);
      });
    // Benchmarks are independent of the graph; a failure here must not block it.
    fetchBenchmark()
      .then((b) => alive && setBench(b))
      .catch((e) => {
        if (e instanceof AuthError) return onLogout();
        /* leave bench null — the section just won't render */
      });
    return () => {
      alive = false;
    };
  }, [onLogout]);

  const { elements, counts } = useMemo(() => buildAggregateGraph(rows), [rows]);

  // initialise / re-initialise the expanded set whenever the graph changes.
  useEffect(() => {
    setExpanded(defaultExpanded(elements));
  }, [elements]);

  const charts = useMemo(
    () => ({
      themes: byTheme(rows),
      payees: topPayees(rows),
      domains: byDomain(rows),
      activity: activityByMonth(rows),
      clusters: topClusters(rows),
      anomalies: anomalyCount(rows),
    }),
    [rows],
  );

  const toggle = (id) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  const expandAll = () =>
    setExpanded(
      new Set(elements.filter((e) => e.data.source == null && e.data.level < 4).map((e) => e.data.id)),
    );
  const collapseAll = () => setExpanded(new Set()); // only tenants remain visible

  const selectedNode = elements.find((e) => e.data.id === selectedId)?.data ?? null;

  const tenantCount = counts.Tenant ?? 0;

  return (
    <div className="app">
      <Toolbar
        search={search}
        onSearch={setSearch}
        onExpandAll={() => {
          expandAll();
          setResetKey((k) => k + 1);
        }}
        onCollapseAll={() => {
          collapseAll();
          setSelectedId(null);
          setResetKey((k) => k + 1);
        }}
        onReset={() => {
          setSearch('');
          setExpanded(defaultExpanded(elements));
          setSelectedId(null);
          setResetKey((k) => k + 1);
        }}
        user={user}
        onLogout={onLogout}
      />

      <div className="main">
        <div className="graph-wrap">
          {!loading && !error && (
            <Explorer
              elements={elements}
              expanded={expanded}
              onToggle={toggle}
              search={search}
              selectedId={selectedId}
              onSelect={setSelectedId}
              resetKey={resetKey}
            />
          )}
          <Legend counts={counts} />
        </div>
        <DetailPanel node={selectedNode} elements={elements} onSelect={setSelectedId} />
      </div>

      <Charts data={charts} />

      <Benchmarks data={bench} />

      <div className={`status${error ? ' error' : ''}`}>
        {loading && `Querying ${getEndpoint()} …`}
        {error && `Could not reach the gateway (${getEndpoint()}): ${error}`}
        {!loading && !error &&
          `${tenantCount} tenants · ${counts.Payee} payees · ${counts.Checkout} checkouts · ${counts.LineItem} line items${charts.anomalies > 0 ? ` · ${charts.anomalies} price flags` : ''} — tap a node to drill in`}
      </div>
    </div>
  );
}
