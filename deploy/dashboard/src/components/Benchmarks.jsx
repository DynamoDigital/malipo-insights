import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { CHART, INK } from '../theme.js';

const axis = { fontSize: 11, fill: INK.textSecondary };
const tooltipStyle = { fontSize: 12, borderRadius: 8, border: `1px solid ${INK.border}` };
const cursor = { fill: 'rgba(37,125,224,0.06)' };
const PEER = '#00b894'; // aqua — validated against the blue primary

const money = (n) =>
  n == null ? '—' : `KES ${Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 })}`;

export default function Benchmarks({ data }) {
  if (!data) return null;

  // Admin / unscoped: a platform-wide per-cluster table (no "own").
  if (data.admin) {
    const rows = data.rows.slice(0, 12).map((r) => ({
      cluster: r.cluster,
      avg: r.global.avgPrice,
      median: r.global.medianPrice,
      items: r.global.items,
      tenants: r.global.tenants,
    }));
    return (
      <div className="charts">
        <div className="card wide">
          <h3>Cross-tenant benchmarks — platform-wide</h3>
          <p className="sub">
            Admin view: average vs median unit price per cluster, across all tenants
            (median resists the skew from a few very large items). k-anonymity (k={data.k})
            applies to non-admin tenants.
          </p>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart layout="vertical" data={rows} margin={{ top: 8, right: 16, bottom: 4, left: 8 }}>
              <CartesianGrid horizontal={false} stroke={INK.grid} />
              <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} />
              <YAxis type="category" dataKey="cluster" tick={axis} tickLine={false} axisLine={false} width={160} />
              <Tooltip contentStyle={tooltipStyle} cursor={cursor} formatter={(v) => money(v)} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="avg" name="mean price" fill={CHART.primary} maxBarSize={10} />
              <Bar dataKey="median" name="median price" fill={PEER} maxBarSize={10} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    );
  }

  // Scoped tenant: you vs peers for released clusters, plus a note on suppressed ones.
  const released = data.rows.filter((r) => !r.suppressed && r.peer);
  const suppressed = data.rows.filter((r) => r.suppressed);
  const chart = released.map((r) => ({
    cluster: r.cluster,
    you: r.own.avgPrice,
    peers: r.peer.avgPrice,
    delta: r.avgDeltaPct,
    tenants: r.peer.tenants,
  }));

  return (
    <div className="charts">
      <div className="card wide">
        <h3>Cross-tenant price benchmarks</h3>
        <p className="sub">
          Your average unit price vs the peer average, per item cluster. Peers exclude
          your own data; a cluster is shown only where ≥ {data.k} other tenants
          contributed — otherwise it stays private.
        </p>

        {chart.length === 0 ? (
          <p className="empty">
            No cluster yet has ≥ {data.k} peer tenants to compare against. Your own activity
            stays private until more tenants share a cluster.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height={Math.max(220, chart.length * 46)}>
            <BarChart layout="vertical" data={chart} margin={{ top: 8, right: 48, bottom: 4, left: 8 }}>
              <CartesianGrid horizontal={false} stroke={INK.grid} />
              <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} />
              <YAxis type="category" dataKey="cluster" tick={axis} tickLine={false} axisLine={false} width={150} />
              <Tooltip
                contentStyle={tooltipStyle}
                cursor={cursor}
                formatter={(v, name) => [money(v), name]}
              />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="you" name="you" fill={CHART.primary} maxBarSize={14} />
              <Bar dataKey="peers" name="peers (avg)" fill={PEER} maxBarSize={14} />
            </BarChart>
          </ResponsiveContainer>
        )}

        {released.length > 0 && (
          <ul className="bench-list">
            {released.map((r, i) => (
              <li key={i}>
                <span>{r.cluster}</span>
                <span className={`delta ${r.avgDeltaPct > 0 ? 'up' : 'down'}`}>
                  {r.avgDeltaPct > 0 ? '+' : ''}
                  {r.avgDeltaPct}% vs peers · {r.peer.tenants} tenants
                </span>
              </li>
            ))}
          </ul>
        )}

        {suppressed.length > 0 && (
          <p className="sub bench-suppressed">
            🔒 {suppressed.length} of your clusters are kept private (fewer than {data.k} peer
            tenants), including {suppressed.slice(0, 3).map((r) => r.cluster).join(', ')}
            {suppressed.length > 3 ? '…' : ''}.
          </p>
        )}
      </div>
    </div>
  );
}
