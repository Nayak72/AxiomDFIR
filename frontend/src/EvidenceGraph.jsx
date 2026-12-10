import React,{useEffect,useState} from 'react';
import {NavLink} from 'react-router-dom';
import {ReactFlow,Background,Controls,Position} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
const label=s=>String(s||'').replaceAll('_',' ');
export default function EvidenceGraph({graph, replayEvents, replayStep = 0}) {
 const [selected, setSelected] = useState(null);
 useEffect(() => setSelected(null), [graph]);
 if (!graph) return <p className="muted">Loading evidence graph…</p>;
 if (!graph.nodes.length) return <p className="muted">No valid evidence relationships to display.</p>;
 const eventNodes = graph.nodes.filter(n => n.kind === 'event');
 const attributeNodes = graph.nodes.filter(n => n.kind !== 'event');
 const height = Math.max(eventNodes.length, attributeNodes.length, 1) * 82;
 const positionAt = (index, count) => (index + 0.5) * height / Math.max(count, 1);
 const replayMode = Array.isArray(replayEvents);
 const currentId = replayMode && replayStep > 0 ? replayEvents[replayStep-1]?.id : null;
 const focusId = replayMode ? currentId : selected;
 const revealedEvents = new Set(replayMode ? replayEvents.slice(0,replayStep).map(e=>e.id) : []);
 const revealedEdges = new Set(replayMode ? graph.edges.filter(e=>revealedEvents.has(e.source)||(e.event_ids||[]).some(id=>revealedEvents.has(id))).map(e=>e.id) : []);
 const revealedNodes = new Set(replayMode ? graph.edges.filter(e=>revealedEdges.has(e.id)).flatMap(e=>[e.source,e.target]) : []);
 for (const eventId of revealedEvents) revealedNodes.add(eventId);
 const relatedEdges = focusId ? graph.edges.filter(e => e.source === focusId || e.target === focusId) : [];
 const relatedIds = new Set(relatedEdges.flatMap(e => [e.source, e.target]));
 const nodes = [
  ...eventNodes.map((n, i) => ({...n, x: 0, y: positionAt(i, eventNodes.length)})),
  ...attributeNodes.map((n, i) => ({...n, x: 470, y: positionAt(i, attributeNodes.length)})),
 ].map(n => ({
  id: n.id, position: {x: n.x, y: n.y}, sourcePosition: Position.Right, targetPosition: Position.Left,
  className: `evidence-graph-node ${n.kind === 'event' ? 'event-node' : 'attribute-node'}${focusId === n.id ? ' focused-node' : ''}${focusId && !relatedIds.has(n.id) && focusId !== n.id ? ' dimmed-node' : ''}${replayMode && !revealedNodes.has(n.id) ? ' unrevealed-graph-item' : ''}`,
  data: {label: <><span className="graph-node-kind">{n.kind === 'event' ? 'EVENT' : label(n.kind).toUpperCase()}</span><span className="graph-node-value">{n.label}</span></>},
 }));
 const edges = graph.edges.map(e => ({id: e.id, source: e.source, target: e.target, type: 'default', style:e.relationship_type==='inferred_association'?{strokeDasharray:'6 4'}:undefined, className: replayMode && !revealedEdges.has(e.id) ? 'unrevealed-graph-item' : focusId && relatedEdges.some(r => r.id === e.id) ? 'focused-edge' : focusId ? 'dimmed-edge' : ''}));
 const selectedNode = graph.nodes.find(n => n.id === selected);
 return <>
  <div className="graph-help"><span>{replayMode ? 'Events and their recorded attributes appear in chronological order. The current event is highlighted.' : 'Events on the left connect to recorded attributes on the right. Select a node to inspect its relationships. Solid lines are observed records; dashed lines are inferred associations.'}</span>{!replayMode && selected && <button className="secondary" onClick={() => setSelected(null)}>Show all relationships</button>}</div>
  <div className="graph"><ReactFlow nodes={nodes} edges={edges} onNodeClick={(_, node) => {if (!replayMode) setSelected(node.id)}} onPaneClick={() => {if (!replayMode) setSelected(null)}} nodesDraggable={false} nodesConnectable={false} fitView fitViewOptions={{padding: 0.18, minZoom: 0.55, maxZoom: 1}} minZoom={0.25} maxZoom={2}>
   <Background color="#91a7aa" gap={22}/><Controls showInteractive={false}/>
  </ReactFlow></div>
  {!replayMode && selectedNode && <div className="graph-details" aria-live="polite"><h3>{label(selectedNode.kind)}: {selectedNode.label}</h3>{selectedNode.evidence_id&&<NavLink to={`/evidence?item=${encodeURIComponent(selectedNode.evidence_id)}`}>Open source evidence</NavLink>}<p>Recorded relationships (solid); inferred associations, when available, use dashed lines. Shared attributes do not establish causation.</p><ul>{relatedEdges.map(edge => {
   const other = graph.nodes.find(n => n.id === (edge.source === selected ? edge.target : edge.source));
   return <li key={edge.id}><span>{label(edge.label)} · {label(edge.relationship_type || "observed")} · evidence {edge.evidence_ids?.join(", ") || "not available"}</span><strong>{other ? `${label(other.kind)}: ${other.label}` : 'Unknown record'}</strong></li>;
  })}</ul></div>}
 </>;
}
