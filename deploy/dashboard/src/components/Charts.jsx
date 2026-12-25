import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { CHART, INK, ANOMALY } from '../theme.js';

const axis = { fontSize: 11, fill: INK.textSecondary };
const tooltipStyle = { fontSize: 12, borderRadius: 8, border: `1px solid ${INK.border}` };
const cursor = { fill: 'rgba(37,125,224,0.06)' };

export default function Charts({ data }) {
  const { themes, payees, domains, activity, clusters, anomalies } = data;

  return (
    <div className="charts">
      {/* 1 — checkouts by business line */}
      <div className="card">
        <h3>Checkouts by business line</h3>
        <p className="sub">Number of checkouts in each theme</p>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={themes} margin={{ top: 8, right: 12, bottom: 4, left: 4 }}>
            <CartesianGrid vertical={false} stroke={INK.grid} />
            <XAxis dataKey="theme" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} interval={0} angle={-12} textAnchor="end" height={54} />
            <YAxis tick={axis} tickLine={false} axisLine={false} width={40} />
            <Tooltip contentStyle={tooltipStyle} cursor={cursor} />
            <Bar dataKey="checkouts" fill={CHART.primary} radius={[4, 4, 0, 0]} maxBarSize={56} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* 2 — top payees by checkout count */}
      <div className="card">
        <h3>Top payees</h3>
        <p className="sub">Payees receiving the most checkouts</p>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart layout="vertical" data={payees} margin={{ top: 8, right: 16, bottom: 4, left: 8 }}>
            <CartesianGrid horizontal={false} stroke={INK.grid} />
            <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} />
            <YAxis type="category" dataKey="payee" tick={axis} tickLine={false} axisLine={false} width={150} />
            <Tooltip contentStyle={tooltipStyle} cursor={cursor} />
            <Bar dataKey="checkouts" fill={CHART.primary} radius={[0, 4, 4, 0]} maxBarSize={18} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* 3 — checkouts by transaction domain */}
      <div className="card">
        <h3>Checkouts by domain</h3>
        <p className="sub">The specific transaction domains</p>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart layout="vertical" data={domains} margin={{ top: 8, right: 16, bottom: 4, left: 8 }}>
            <CartesianGrid horizontal={false} stroke={INK.grid} />
            <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} />
            <YAxis type="category" dataKey="domain" tick={axis} tickLine={false} axisLine={false} width={170} />
            <Tooltip contentStyle={tooltipStyle} cursor={cursor} />
            <Bar dataKey="checkouts" fill={CHART.primary} radius={[0, 4, 4, 0]} maxBarSize={16} />
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* 4 — activity over time */}
      {activity && activity.length > 0 && (
        <div className="card">
          <h3>Activity over time</h3>
          <p className="sub">Checkouts per month</p>
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={activity} margin={{ top: 8, right: 12, bottom: 4, left: 4 }}>
              <CartesianGrid vertical={false} stroke={INK.grid} />
              <XAxis dataKey="month" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} />
              <YAxis tick={axis} tickLine={false} axisLine={false} width={40} />
              <Tooltip contentStyle={tooltipStyle} />
              <Line type="monotone" dataKey="checkouts" stroke={CHART.primary} strokeWidth={2} dot={{ r: 2.5, fill: CHART.primary }} activeDot={{ r: 5 }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* 5 — item clusters (ML loop) with price-anomaly overlay */}
      {clusters && clusters.length > 0 && (
        <div className="card">
          <h3>
            Top item clusters
            {anomalies > 0 && (
              <span className="flag-badge" title="Line items flagged as price anomalies">
                ⚠ {anomalies} price flags
              </span>
            )}
          </h3>
          <p className="sub">Items grouped by name similarity; red = flagged as a price anomaly</p>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart layout="vertical" data={clusters} margin={{ top: 8, right: 16, bottom: 4, left: 8 }}>
              <CartesianGrid horizontal={false} stroke={INK.grid} />
              <XAxis type="number" tick={axis} tickLine={false} axisLine={{ stroke: INK.baseline }} />
              <YAxis type="category" dataKey="cluster" tick={axis} tickLine={false} axisLine={false} width={160} />
              <Tooltip contentStyle={tooltipStyle} cursor={cursor} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="normal" name="items" stackId="c" fill={CHART.primary} maxBarSize={18} />
              <Bar dataKey="anomalies" name="flagged" stackId="c" fill={ANOMALY} radius={[0, 4, 4, 0]} maxBarSize={18} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}
