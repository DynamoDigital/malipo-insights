import { useEffect, useMemo, useRef } from 'react';
import cytoscape from 'cytoscape';
import fcose from 'cytoscape-fcose';
import { NODE_TYPES, INK, ANOMALY } from '../theme.js';

cytoscape.use(fcose);

const typeStyles = Object.entries(NODE_TYPES).map(([type, t]) => ({
  selector: `node[type="${type}"]`,
  style: { 'background-color': t.light, width: t.size, height: t.size, shape: t.shape },
}));

const LAYOUT = {
  name: 'fcose',
  quality: 'proof',
  animate: true,
  animationDuration: 500,
  nodeRepulsion: 9000,
  idealEdgeLength: 90,
  nodeSeparation: 80,
  padding: 40,
};

// A node is visible iff every ancestor (walking up `pid`) is expanded.
// Tenants (level 0) are always visible.
function computeVisible(index, expandedSet) {
  const vis = new Set();
  for (const [id, n] of index) {
    if (n.level === 0) {
      vis.add(id);
      continue;
    }
    let ok = true;
    let a = n.pid;
    while (a) {
      if (!expandedSet.has(a)) {
        ok = false;
        break;
      }
      a = index.get(a)?.pid ?? null;
    }
    if (ok) vis.add(id);
  }
  return vis;
}

export default function Explorer({ elements, expanded, onToggle, search, selectedId, onSelect, resetKey }) {
  const containerRef = useRef(null);
  const cyRef = useRef(null);

  // id -> { pid, level } for ancestor walks (stable per elements).
  const index = useMemo(() => {
    const m = new Map();
    for (const e of elements) {
      if (e.data.source == null) m.set(e.data.id, { pid: e.data.pid ?? null, level: e.data.level });
    }
    return m;
  }, [elements]);

  useEffect(() => {
    if (!containerRef.current) return;
    const cy = cytoscape({
      container: containerRef.current,
      elements,
      minZoom: 0.15,
      maxZoom: 2.5,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'text-valign': 'bottom',
            'text-halign': 'center',
            'text-margin-y': 4,
            'font-size': 9,
            'font-weight': 600,
            color: INK.textPrimary,
            'text-wrap': 'wrap',
            'text-max-width': 100,
            'border-width': 2,
            'border-color': '#ffffff',
          },
        },
        ...typeStyles,
        // expandable nodes with collapsed children get a cue ring
        { selector: 'node.expandable', style: { 'border-color': INK.baseline, 'border-width': 3 } },
        {
          selector: 'edge',
          style: {
            width: 1.4,
            'line-color': INK.edge,
            'curve-style': 'bezier',
            'target-arrow-shape': 'triangle',
            'target-arrow-color': INK.edge,
            'arrow-scale': 0.7,
          },
        },
        { selector: '.hidden', style: { display: 'none' } },
        { selector: '.dim', style: { opacity: 0.18 } },
        // price-anomaly flag: a red ring on flagged line items (and ancestors
        // whose subtree contains a flag). Placed before sel/match so selection
        // and search highlights still win.
        { selector: 'node[?anomaly]', style: { 'border-width': 4, 'border-color': ANOMALY } },
        { selector: 'node[nAnomalies > 0][level < 4]', style: { 'border-color': ANOMALY } },
        { selector: 'node.sel', style: { 'border-width': 4, 'border-color': INK.edgeHi } },
        { selector: 'edge.hl', style: { 'line-color': INK.edgeHi, 'target-arrow-color': INK.edgeHi, width: 3 } },
        { selector: 'node.match', style: { 'border-width': 4, 'border-color': '#f2a600' } },
      ],
      layout: { name: 'preset' }, // real layout runs in the visibility effect
    });

    cy.on('tap', 'node', (evt) => {
      const n = evt.target;
      onSelect(n.id());
      // expand/collapse non-leaf nodes
      if (n.data('level') < 4) onToggle(n.id());
    });
    cy.on('tap', (evt) => {
      if (evt.target === cy) onSelect(null);
    });

    cyRef.current = cy;
    return () => {
      cy.destroy();
      cyRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [elements]);

  // Visibility + highlight; relayout the visible subgraph when it changes.
  const expandedKey = useMemo(() => [...expanded].sort().join('|'), [expanded]);
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    const expandedSet = new Set(expanded);
    const vis = computeVisible(index, expandedSet);

    cy.batch(() => {
      cy.elements().removeClass('hidden dim sel hl match expandable');
      cy.nodes().forEach((n) => {
        if (!vis.has(n.id())) n.addClass('hidden');
        // mark nodes that have children but aren't expanded
        else if (n.data('level') < 4 && !expandedSet.has(n.id())) {
          const hasKids = cy.edges(`[source="${n.id()}"]`).nonempty();
          if (hasKids) n.addClass('expandable');
        }
      });
      cy.edges().forEach((e) => {
        if (!vis.has(e.source().id()) || !vis.has(e.target().id())) e.addClass('hidden');
      });

      const q = search.trim().toLowerCase();
      if (q) {
        const matches = cy.nodes(':visible').filter((n) => (n.data('label') || '').toLowerCase().includes(q));
        cy.nodes(':visible').not(matches).addClass('dim');
        matches.addClass('match');
      }
      if (selectedId) {
        const sel = cy.getElementById(selectedId);
        if (sel.nonempty()) {
          sel.addClass('sel');
          sel.connectedEdges().addClass('hl');
        }
      }
    });

    const visibleEls = cy.elements(':visible');
    if (visibleEls.nonempty()) visibleEls.layout(LAYOUT).run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [expandedKey, index]);

  // search + selection only (no relayout)
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.batch(() => {
      cy.elements().removeClass('dim sel hl match');
      const q = search.trim().toLowerCase();
      if (q) {
        const matches = cy.nodes(':visible').filter((n) => (n.data('label') || '').toLowerCase().includes(q));
        cy.nodes(':visible').not(matches).addClass('dim');
        matches.addClass('match');
      }
      if (selectedId) {
        const sel = cy.getElementById(selectedId);
        if (sel.nonempty()) {
          sel.addClass('sel');
          sel.connectedEdges().addClass('hl');
        }
      }
    });
  }, [search, selectedId]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy || resetKey === 0) return;
    cy.elements(':visible').layout(LAYOUT).run();
  }, [resetKey]);

  return <div id="cy" ref={containerRef} />;
}
