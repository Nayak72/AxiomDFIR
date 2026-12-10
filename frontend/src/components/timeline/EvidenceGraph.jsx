import React, { useEffect, useMemo, useState } from 'react';
import { ReactFlow, Background, Controls, Position, MarkerType } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { useInvestigation } from '../../context/InvestigationContext.jsx';
import { label } from '../../utils/format.js';

const COLUMN_X = {
  source_ip: 20,
  username: 310,
  session_id: 610,
  hostname: 610,
  job_id: 910,
  file_name: 1210,
  destination_ip: 1210,
  event: 610,
  evidence: 1490,
};

export default function EvidenceGraph({ graph, replayEvents, replayStep = 0 }) {
  const { openInspector } = useInvestigation();
  const [selectedId, setSelectedId] = useState(null);
  const [showEvents, setShowEvents] = useState(false);
  const [kindFilter, setKindFilter] = useState('all');
  const [relFilter, setRelFilter] = useState('all');

  const replayMode = Array.isArray(replayEvents);

  useEffect(() => {
    setSelectedId(null);
  }, [graph]);

  const { nodes, edges, nodesById, rawEdges } = useMemo(() => {
    if (!graph?.nodes?.length) return { nodes: [], edges: [], nodesById: {}, rawEdges: [] };

    const allNodesById = Object.fromEntries(graph.nodes.map((n) => [n.id, n]));
    const visibleRawNodes = graph.nodes.filter((n) => {
      if (!showEvents && !replayMode && (n.kind === 'event' || n.kind === 'evidence')) return false;
      if (replayMode && (n.kind === 'event' || n.kind === 'evidence')) return false;
      if (kindFilter !== 'all' && n.kind !== kindFilter) return false;
      return true;
    });

    const visibleNodeIds = new Set(visibleRawNodes.map((n) => n.id));
    const filteredEdges = graph.edges.filter((e) => {
      if (!visibleNodeIds.has(e.source) || !visibleNodeIds.has(e.target)) return false;
      if (relFilter !== 'all' && e.relationship_type !== relFilter) return false;
      return true;
    });

    // Deterministic non-overlapping vertical layout grouped by column X
    const colBuckets = {};
    for (const n of visibleRawNodes) {
      const col = COLUMN_X[n.kind] ?? 480;
      colBuckets[col] = colBuckets[col] || [];
      colBuckets[col].push(n);
    }

    const revealedEvents = new Set(replayMode ? replayEvents.slice(0, replayStep).map((e) => e.id) : []);
    const currentEventId = replayMode && replayStep > 0 ? replayEvents[replayStep - 1]?.id : null;
    const revealedEdgeIds = new Set(
      replayMode
        ? filteredEdges.filter((e) => (e.event_ids || []).some((id) => revealedEvents.has(id))).map((e) => e.id)
        : []
    );
    const revealedNodeIds = new Set(
      replayMode
        ? filteredEdges.filter((e) => revealedEdgeIds.has(e.id)).flatMap((e) => [e.source, e.target])
        : []
    );
    const currentFocusedNodes = new Set(
      replayMode && currentEventId
        ? filteredEdges.filter((e) => (e.event_ids || []).includes(currentEventId)).flatMap((e) => [e.source, e.target])
        : []
    );

    const relatedEdges = selectedId
      ? filteredEdges.filter((e) => e.source === selectedId || e.target === selectedId)
      : [];
    const relatedNodeIds = new Set(relatedEdges.flatMap((e) => [e.source, e.target]));

    const flowNodes = [];
    for (const [colStr, group] of Object.entries(colBuckets)) {
      const x = Number(colStr);
      group.sort((a, b) => a.kind.localeCompare(b.kind) || String(a.label).localeCompare(String(b.label)));
      group.forEach((n, idx) => {
        const y = idx * 114 + 28;
        const isCurrentReplay = replayMode && currentFocusedNodes.has(n.id);
        const isFocused = replayMode ? isCurrentReplay : selectedId === n.id;
        const isDimmed = !replayMode && selectedId && !relatedNodeIds.has(n.id) && selectedId !== n.id;
        const hiddenReplay = replayMode && !revealedNodeIds.has(n.id);
        flowNodes.push({
          id: n.id,
          position: { x, y },
          sourcePosition: Position.Right,
          targetPosition: Position.Left,
          className: `entity-node ${n.kind === 'event' ? 'event-node' : ''}${isFocused ? ' focused-node' : ''}${isDimmed ? ' dimmed-node' : ''}${hiddenReplay ? ' unrevealed-graph-item' : ''}`,
          data: {
            raw: n,
            label: (
              <>
                <span className="graph-node-kicker">{label(n.kind)}</span>
                <span className="graph-node-title">{n.label}</span>
              </>
            ),
          },
        });
      });
    }

    // Deduplicate parallel entity-to-entity edges with same (source, target, label, relationship_type)
    const collapsed = new Map();
    for (const e of filteredEdges) {
      const key = `${e.source}|${e.target}|${e.label}|${e.relationship_type}`;
      if (!collapsed.has(key)) {
        collapsed.set(key, { ...e, event_ids: [...(e.event_ids || [])], evidence_ids: [...(e.evidence_ids || [])] });
      } else {
        const prev = collapsed.get(key);
        prev.event_ids = [...new Set([...prev.event_ids, ...(e.event_ids || [])])];
        prev.evidence_ids = [...new Set([...prev.evidence_ids, ...(e.evidence_ids || [])])];
      }
    }

    const flowEdges = [...collapsed.values()].map((e) => {
      const isCurrentEdge = replayMode && currentEventId && (e.event_ids || []).includes(currentEventId);
      const isFocused = replayMode
        ? isCurrentEdge
        : selectedId && (e.source === selectedId || e.target === selectedId);
      const isDimmed = !replayMode && selectedId && !isFocused;
      const hiddenReplay = replayMode && !revealedEdgeIds.has(e.id) && !(e.event_ids || []).some((id) => revealedEvents.has(id));
      const srcNode = allNodesById[e.source];
      const tgtNode = allNodesById[e.target];
      const isInferred = e.relationship_type === 'inferred_association';
      return {
        id: e.id,
        source: e.source,
        target: e.target,
        label: isInferred ? 'inferred' : e.label,
        ariaLabel: `${isInferred ? 'inferred ' : ''}${e.label}: ${srcNode?.label || e.source} to ${tgtNode?.label || e.target}`,
        labelStyle: { fill: '#A4AFB8', fontSize: 10 },
        labelBgStyle: { fill: '#171A1E', fillOpacity: 0.85 },
        type: 'smoothstep',
        markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: '#5A6B78' },
        style: e.relationship_type === 'inferred_association' ? { strokeDasharray: '5 4' } : undefined,
        className: hiddenReplay ? 'unrevealed-graph-item' : isFocused ? 'focused-edge' : isDimmed ? 'dimmed-edge' : '',
        data: { raw: e },
      };
    });

    return { nodes: flowNodes, edges: flowEdges, nodesById: allNodesById, rawEdges: filteredEdges };
  }, [graph, showEvents, kindFilter, relFilter, replayMode, replayEvents, replayStep, selectedId]);

  if (!graph) return <p className="muted">Loading evidence graph…</p>;
  if (!graph.nodes?.length) return <p className="muted">No valid evidence relationships to display.</p>;

  return (
    <div style={{ display: 'grid', gap: 10 }}>
      {!replayMode && (
        <div className="filter-toolbar">
          <select className="select" aria-label="Filter entity type" value={kindFilter} onChange={(e) => setKindFilter(e.target.value)}>
            <option value="all">All entity types</option>
            {['username', 'hostname', 'session_id', 'file_name', 'job_id', 'source_ip', 'destination_ip'].map((k) => (
              <option key={k} value={k}>{label(k)}</option>
            ))}
          </select>
          <select className="select" aria-label="Filter relationship type" value={relFilter} onChange={(e) => setRelFilter(e.target.value)}>
            <option value="all">All relationships</option>
            <option value="observed">Observed (solid)</option>
            <option value="inferred_association">Inferred (dashed)</option>
          </select>
          <label className="check-row" style={{ fontSize: 12 }}>
            <input type="checkbox" checked={showEvents} onChange={(e) => setShowEvents(e.target.checked)} />
            Show event & evidence nodes
          </label>
          {selectedId && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelectedId(null)}>
              Clear focus
            </button>
          )}
          <span className="muted" style={{ marginLeft: 'auto', fontSize: 11 }}>
            Solid = observed · Dashed = inferred
          </span>
        </div>
      )}

      <div className="graph-canvas-wrap">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodeClick={(_, node) => {
            if (replayMode) return;
            setSelectedId(node.id);
            const rels = rawEdges.filter((e) => e.source === node.id || e.target === node.id);
            openInspector('graph_node', { node: node.data.raw, relatedEdges: rels, nodesById });
          }}
          onEdgeClick={(_, edge) => {
            if (replayMode) return;
            openInspector('graph_edge', { edge: edge.data.raw, nodesById });
          }}
          onPaneClick={() => {
            if (!replayMode) setSelectedId(null);
          }}
          nodesDraggable={false}
          nodesConnectable={false}
          fitView
          fitViewOptions={{ padding: 0.16, minZoom: 0.45, maxZoom: 1.1 }}
          minZoom={0.25}
          maxZoom={2}
        >
          <Background color="#2B3239" gap={20} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
    </div>
  );
}
