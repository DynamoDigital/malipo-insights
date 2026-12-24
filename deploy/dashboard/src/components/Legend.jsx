import { NODE_TYPES } from '../theme.js';

export default function Legend({ counts }) {
  return (
    <div className="legend">
      <div className="title">Node types</div>
      {Object.entries(NODE_TYPES).map(([type, t]) => (
        <div className="row" key={type}>
          <span className="swatch" style={{ background: t.light }} />
          <span>
            {t.label}
            {counts?.[type] != null ? ` (${counts[type]})` : ''}
          </span>
        </div>
      ))}
    </div>
  );
}
