import { NODE_TYPES } from '../theme.js';

const money = (n) => (n == null ? '—' : `KES ${Number(n).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);

export default function DetailPanel({ node, elements, onSelect }) {
  if (!node) {
    return (
      <aside className="detail">
        <div className="kicker">Detail</div>
        <h2>Nothing selected</h2>
        <p className="empty">Click a node to inspect it. Clicking a Tenant / business line / payee / checkout also expands it.</p>
      </aside>
    );
  }

  const nodes = elements.filter((e) => e.data.source == null).map((e) => e.data);
  const edges = elements.filter((e) => e.data.source != null).map((e) => e.data);
  const nodeById = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const typeColor = NODE_TYPES[node.type]?.light ?? '#666';
  const typeLabel = NODE_TYPES[node.type]?.label ?? node.type;

  const children = edges.filter((e) => e.source === node.id).map((e) => nodeById[e.target]).filter(Boolean);

  let stats = [];
  let listTitle = '';
  let list = [];

  if (node.type === 'Tenant' || node.type === 'Theme' || node.type === 'Payee') {
    stats = [
      { num: node.nCheckouts ?? '—', lbl: 'checkouts' },
      { num: node.nItems ?? '—', lbl: 'line items' },
      { num: money(node.value).replace('KES ', ''), lbl: 'value (KES)' },
    ];
    if (node.nAnomalies > 0) stats.push({ num: node.nAnomalies, lbl: 'price flags', flag: true });
    if (node.type === 'Payee' && node.billerType) {
      stats.unshift({ num: node.billerType.toLowerCase(), lbl: 'payee type' });
    }
    listTitle =
      node.type === 'Tenant' ? 'Business lines' : node.type === 'Theme' ? 'Payees' : 'Checkouts';
    list = children
      .sort((a, b) => (b.nCheckouts ?? b.value ?? 0) - (a.nCheckouts ?? a.value ?? 0))
      .slice(0, 40)
      .map((c) => ({
        id: c.id,
        label: c.label,
        price: c.type === 'Checkout' ? c.value : null,
        meta: c.type !== 'Checkout' ? `${c.nCheckouts} checkouts` : null,
      }));
  } else if (node.type === 'Checkout') {
    stats = [
      { num: node.nItems ?? '—', lbl: 'line items' },
      { num: money(node.value).replace('KES ', ''), lbl: 'value (KES)' },
    ];
    if (node.nAnomalies > 0) stats.push({ num: node.nAnomalies, lbl: 'price flags', flag: true });
    listTitle = node.domain ? `Line items · ${node.domain}` : 'Line items';
    list = children
      .sort((a, b) => (b.price ?? 0) - (a.price ?? 0))
      .map((m) => ({ id: m.id, label: m.label, price: m.price, flag: m.anomaly }));
  } else if (node.type === 'LineItem') {
    const checkout = node.checkout ? nodeById[node.checkout] : null;
    stats = [
      { num: node.price != null ? node.price.toFixed(2) : '—', lbl: 'unit price (KES)' },
      { num: node.qty ?? '—', lbl: 'qty' },
    ];
    if (node.clusterAvg != null) {
      stats.push({ num: node.clusterAvg.toFixed(2), lbl: 'cluster avg (KES)' });
    }
    listTitle = 'Links';
    list = [
      node.cluster && { id: null, label: `cluster · ${node.cluster}`, price: null },
      node.anomaly && {
        id: null,
        label: node.anomalyDesc || 'Price anomaly',
        price: null,
        flag: true,
      },
      checkout && { id: checkout.id, label: `on ${checkout.label}`, price: null },
      node.date && { id: null, label: `date ${node.date.slice(0, 10)}`, price: null },
    ].filter(Boolean);
  }

  return (
    <aside className="detail">
      <div className="kicker">{node.id}</div>
      <h2>{node.label}</h2>
      <span className="type-pill" style={{ background: typeColor }}>
        {typeLabel}
      </span>

      <div className="stat-row">
        {stats.map((s, i) => (
          <div className={`stat${s.flag ? ' flag' : ''}`} key={i}>
            <div className="num">{s.num}</div>
            <div className="lbl">{s.lbl}</div>
          </div>
        ))}
      </div>

      <div className="section-head">{listTitle}</div>
      {list.length === 0 ? (
        <p className="empty">None.</p>
      ) : (
        <ul>
          {list.map((row, i) => (
            <li
              key={i}
              className={row.flag ? 'flag' : undefined}
              style={{ cursor: row.id ? 'pointer' : 'default' }}
              onClick={() => row.id && onSelect(row.id)}
            >
              <span>{row.flag ? `⚠ ${row.label}` : row.label}</span>
              {row.price != null && <span className="price">{money(row.price)}</span>}
              {row.meta && <span className="price">{row.meta}</span>}
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
