import React, { useEffect, useState } from 'react';
import axios from 'axios';
import { api, fetchEvidenceDetails } from '../../services/api.js';
import { useInvestigation } from '../../context/InvestigationContext.jsx';
import { StatusBadge } from './StatusBadge.jsx';
import { formatBytes, formatUtc, label, pct } from '../../utils/format.js';

function EvidenceInspectorBody({ item }) {
  const { workspace, act, mutating, openRecoverModal, openInspector } = useInvestigation();
  const [tab, setTab] = useState('overview');
  const [records, setRecords] = useState([]);
  const [custody, setCustody] = useState([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [showRaw, setShowRaw] = useState(false);
  const [copied, setCopied] = useState('');

  // Keep local item synced with latest workspace evidence list
  const current = workspace?.evidence?.find((e) => e.id === item.id) || item;

  useEffect(() => {
    setTab('overview');
    setShowRaw(false);
    setCopied('');
  }, [current.id]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setErr('');
    fetchEvidenceDetails(current.id, controller.signal)
      .then(([evRes, custRes]) => {
        setRecords(evRes.data);
        setCustody(custRes.data);
      })
      .catch((e) => {
        if (!axios.isCancel(e)) setErr('Could not load evidence records and custody.');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [current.id, current.verified_at, current.is_active]);

  const linkedFindings = (workspace?.investigation?.findings || []).filter((f) =>
    f.evidence_ids?.includes(current.id)
  );

  const copyHash = async (val) => {
    try {
      await navigator.clipboard.writeText(val);
      setCopied('Hash copied.');
    } catch {
      setCopied('Select the hash text to copy.');
    }
  };

  return (
    <>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
        <span className="mono badge badge-accent">{current.display_id || current.id.slice(0, 8)}</span>
        <StatusBadge value={current.integrity_status} />
        <StatusBadge
          value={current.is_active ? 'Active' : 'Superseded'}
          tone={current.is_active ? 'info' : 'warning'}
        />
      </div>

      <div className="tabs-bar" style={{ marginBottom: 4 }}>
        {['overview', 'integrity', 'records', 'findings', 'custody'].map((t) => (
          <button
            key={t}
            type="button"
            className={`tab-btn ${tab === t ? 'active' : ''}`}
            onClick={() => setTab(t)}
          >
            {label(t)}
          </button>
        ))}
      </div>

      {err && <div className="notice-bar danger">{err}</div>}
      {loading && <div className="loading-skeleton">Loading evidence details…</div>}

      {tab === 'overview' && (
        <dl className="kv-list">
          <dt>Filename</dt>
          <dd>{current.original_filename}</dd>
          <dt>Internal UUID</dt>
          <dd className="mono">{current.id}</dd>
          <dt>Category</dt>
          <dd>{label(current.source_type)}</dd>
          <dt>File size</dt>
          <dd>{formatBytes(current.file_size)} ({current.file_size} B)</dd>
          <dt>Source</dt>
          <dd>{current.metadata?.source_description || 'Not documented'}</dd>
          <dt>Collector</dt>
          <dd>{current.metadata?.collector || 'Not documented'}</dd>
          <dt>Acquisition method</dt>
          <dd>{current.metadata?.acquisition_method || 'Not documented'}</dd>
          <dt>Acquired at</dt>
          <dd className="mono">{current.metadata?.acquired_at || 'Not documented'}</dd>
          <dt>Provenance notes</dt>
          <dd>{current.metadata?.provenance_notes || 'Not documented'}</dd>
          <dt>Parsed records</dt>
          <dd>{loading ? 'Loading…' : records.length}</dd>
          {current.replaces_evidence_id && (
            <>
              <dt>Recovered from</dt>
              <dd className="mono">{current.replaces_evidence_id}</dd>
            </>
          )}
          {current.superseded_by && (
            <>
              <dt>Superseded by</dt>
              <dd className="mono">{current.superseded_by}</dd>
            </>
          )}
        </dl>
      )}

      {tab === 'integrity' && (
        <div style={{ display: 'grid', gap: 10 }}>
          <div>
            <div className="muted" style={{ marginBottom: 4 }}>Reference SHA-256</div>
            <div className="hash-box">{current.sha256}</div>
            <button type="button" className="btn btn-secondary btn-sm" style={{ marginTop: 6 }} onClick={() => copyHash(current.sha256)}>
              Copy reference hash
            </button>
          </div>
          <div>
            <div className="muted" style={{ marginBottom: 4 }}>Current SHA-256</div>
            <div className="hash-box">{current.current_sha256 || 'Not available'}</div>
          </div>
          <div className="muted">
            Last verified: <span className="mono">{formatUtc(current.verified_at)}</span>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={mutating}
              onClick={() => act(() => api.post(`/evidence/${current.id}/verify`), 'Integrity verified.')}
            >
              Verify integrity
            </button>
            {current.is_active && current.integrity_status !== 'VERIFIED' && (
              <button type="button" className="btn btn-sm" onClick={() => openRecoverModal(current)}>
                Recover / re-acquire
              </button>
            )}
          </div>
          <div className="notice-bar">
            A matching hash confirms registered bytes have not changed on disk; it does not establish truth or lawful acquisition.
          </div>
          {copied && <div className="muted" role="status">{copied}</div>}
        </div>
      )}

      {tab === 'records' && (
        <div style={{ display: 'grid', gap: 8 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <span className="muted">{records.length} normalized records</span>
            <label className="check-row" style={{ fontSize: 11 }}>
              <input type="checkbox" checked={showRaw} onChange={(e) => setShowRaw(e.target.checked)} />
              Raw JSON
            </label>
          </div>
          {!records.length && !loading && <p className="muted">No parsed records.</p>}
          {records.length > 0 && !showRaw && (
            <div className="table-wrap" style={{ maxHeight: 380 }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ref</th>
                    <th>UTC</th>
                    <th>Summary</th>
                  </tr>
                </thead>
                <tbody>
                  {records.map((rec) => (
                    <tr key={rec.id}>
                      <td className="mono">{rec.raw_reference}</td>
                      <td className="mono">{formatUtc(rec.timestamp_utc)}</td>
                      <td>
                        <button type="button" className="table-link" onClick={() => openInspector('event', rec)}>
                          {rec.description || rec.details?.event_id}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {records.length > 0 && showRaw && (
            <div style={{ display: 'grid', gap: 6, maxHeight: 380, overflow: 'auto' }}>
              {records.map((rec) => (
                <pre key={rec.id} className="hash-box" style={{ margin: 0 }}>
                  {JSON.stringify(rec.details, null, 2)}
                </pre>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'findings' && (
        <div style={{ display: 'grid', gap: 8 }}>
          {!linkedFindings.length && <p className="muted">No rule findings currently reference this evidence item.</p>}
          {linkedFindings.map((f) => (
            <div key={f.finding_id} className="section-block" style={{ padding: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                <strong>{f.title}</strong>
                <span className="mono muted">{f.rule_id}</span>
              </div>
              <p className="text-secondary" style={{ fontSize: 12, marginTop: 4 }}>{f.description}</p>
              <button type="button" className="table-link" style={{ marginTop: 6, fontSize: 11 }} onClick={() => openInspector('finding', f)}>
                Inspect full finding
              </button>
            </div>
          ))}
        </div>
      )}

      {tab === 'custody' && (
        <div style={{ display: 'grid', gap: 8 }}>
          <div className="table-wrap" style={{ maxHeight: 380 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Time</th>
                </tr>
              </thead>
              <tbody>
                {custody.map((c) => (
                  <tr key={c.id}>
                    <td>
                      <strong>{label(c.action)}</strong>
                      {c.details && <div className="muted">{c.details}</div>}
                    </td>
                    <td>{c.performed_by}</td>
                    <td className="mono">{formatUtc(c.timestamp)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">Basic laboratory documentation, not a tamper-proof legal chain of custody.</p>
        </div>
      )}
    </>
  );
}

function EventInspectorBody({ event }) {
  const { workspace, openEvidenceById, openInspector } = useInvestigation();
  const [showRaw, setShowRaw] = useState(false);

  const relatedFindings = (workspace?.investigation?.findings || []).filter((f) =>
    f.event_ids?.includes(event.id)
  );

  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        <StatusBadge value={event.relevance_level || 'directly_relevant'} />
        <StatusBadge value={event.valid ? 'VERIFIED' : 'INVALID'} tone={event.valid ? 'success' : 'danger'} />
      </div>
      <div className="section-block" style={{ padding: 10 }}>
        <strong>{event.description}</strong>
        <p className="muted" style={{ marginTop: 4 }}>{event.relevance_explanation}</p>
      </div>
      <dl className="kv-list">
        <dt>Source record ID</dt>
        <dd className="mono">{event.details?.event_id}</dd>
        <dt>UTC timestamp</dt>
        <dd className="mono">{event.timestamp_utc}</dd>
        <dt>Original timestamp</dt>
        <dd className="mono">{event.original_timestamp}</dd>
        <dt>Category</dt>
        <dd>{label(event.source_type)}</dd>
        <dt>Host</dt>
        <dd className="mono">{event.hostname || '—'}</dd>
        <dt>Account</dt>
        <dd className="mono">{event.username || '—'}</dd>
        <dt>Source IP</dt>
        <dd className="mono">{event.source_ip || '—'}</dd>
        <dt>Destination IP</dt>
        <dd className="mono">{event.destination_ip || '—'}</dd>
      </dl>

      <div>
        <div className="muted" style={{ marginBottom: 4 }}>Source evidence references</div>
        {event.source_references?.map((ref, idx) => (
          <div key={idx} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 0', borderBottom: '1px solid var(--border-subtle)', fontSize: 12 }}>
            <button type="button" className="table-link mono" onClick={() => openEvidenceById(ref.evidence_id)}>
              {ref.evidence_display_id || ref.evidence_id.slice(0, 8)}
            </button>
            <span className="mono muted">{ref.raw_reference}</span>
          </div>
        ))}
      </div>

      {relatedFindings.length > 0 && (
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>Linked rule findings</div>
          {relatedFindings.map((f) => (
            <div key={f.finding_id} style={{ padding: '4px 0' }}>
              <button type="button" className="table-link" onClick={() => openInspector('finding', f)}>
                {f.rule_id}: {f.title}
              </button>
            </div>
          ))}
        </div>
      )}

      <div>
        <label className="check-row" style={{ fontSize: 11, marginBottom: 6 }}>
          <input type="checkbox" checked={showRaw} onChange={(e) => setShowRaw(e.target.checked)} />
          Show raw source fields (JSON)
        </label>
        {showRaw && <pre className="hash-box" style={{ margin: 0 }}>{JSON.stringify(event.details, null, 2)}</pre>}
      </div>
    </div>
  );
}

function FindingInspectorBody({ finding }) {
  const { openEvidenceById } = useInvestigation();
  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        <span className="mono badge badge-accent">{finding.rule_id}</span>
        <StatusBadge value={finding.status === 'unknown' ? 'INCONCLUSIVE' : 'VERIFIED'} text={finding.status} />
      </div>
      <div className="section-block" style={{ padding: 10 }}>
        <strong>{finding.title}</strong>
        <p className="text-secondary" style={{ marginTop: 4, fontSize: 12 }}>{finding.description}</p>
      </div>
      <div>
        <div className="muted" style={{ marginBottom: 4 }}>Supporting evidence</div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {finding.evidence_ids?.map((eid) => {
            const ref = finding.source_references?.find((r) => r.evidence_id === eid);
            return (
              <button key={eid} type="button" className="btn btn-secondary btn-sm mono" onClick={() => openEvidenceById(eid)}>
                {ref?.evidence_display_id || eid.slice(0, 8)}
              </button>
            );
          })}
          {!finding.evidence_ids?.length && <span className="muted">None</span>}
        </div>
      </div>
      {finding.triggering_records?.length > 0 && (
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>Triggering source records ({finding.triggering_records.length})</div>
          <div className="table-wrap" style={{ maxHeight: 220 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Record</th>
                  <th>Ref</th>
                  <th>Relevance</th>
                </tr>
              </thead>
              <tbody>
                {finding.triggering_records.map((rec, i) => (
                  <tr key={i}>
                    <td className="mono">{rec.raw_event_id || rec.event_id}</td>
                    <td className="mono">{rec.raw_reference}</td>
                    <td>{label(rec.relevance_level)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {finding.conflicting_context?.length > 0 && (
        <div className="notice-bar warning">
          <div>
            <strong>Conflicting context</strong>
            {finding.conflicting_context.map((c, i) => (
              <div key={i}>{c}</div>
            ))}
          </div>
        </div>
      )}
      {finding.limitations?.length > 0 && (
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>Methodological limitations</div>
          <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12, color: 'var(--text-secondary)', display: 'grid', gap: 4 }}>
            {finding.limitations.map((lim, i) => (
              <li key={i}>{lim}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function RecommendationInspectorBody({ rec }) {
  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <dl className="kv-list">
        <dt>Source category</dt>
        <dd>{label(rec.source_type)}</dd>
        <dt>Priority score</dt>
        <dd className="mono">{rec.priority_score?.toFixed(4)}</dd>
        <dt>Information gain</dt>
        <dd className="mono">{rec.information_gain_bits?.toFixed(3)} bits</dd>
        <dt>Expected entropy</dt>
        <dd className="mono">{rec.expected_posterior_entropy_bits?.toFixed(3)} bits</dd>
        <dt>Modeled cost</dt>
        <dd className="mono">{rec.estimated_cost_minutes} min</dd>
        <dt>Contradiction risk</dt>
        <dd className="mono">
          {rec.potential_contradiction_risk == null ? 'N/A (tied)' : pct(rec.potential_contradiction_risk)}
        </dd>
      </dl>
      {rec.recommendation_reason && (
        <div className="notice-bar info">{rec.recommendation_reason}</div>
      )}
      <div>
        <div className="muted" style={{ marginBottom: 4 }}>Possible observation outcomes</div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Outcome</th>
                <th>P(outcome)</th>
                <th>Entropy</th>
                <th>Top support</th>
              </tr>
            </thead>
            <tbody>
              {rec.possible_outcomes?.map((o) => {
                const top = Object.entries(o.posterior).sort((a, b) => b[1] - a[1])[0];
                return (
                  <tr key={o.outcome}>
                    <td>{label(o.outcome)}</td>
                    <td className="mono">{pct(o.probability)}</td>
                    <td className="mono">{o.entropy_bits.toFixed(3)}</td>
                    <td className="mono">{label(top[0])} ({pct(top[1])})</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function GraphElementInspectorBody({ type, item }) {
  const { openEvidenceById } = useInvestigation();
  if (type === 'graph_node') {
    const { node, relatedEdges, nodesById } = item;
    return (
      <div style={{ display: 'grid', gap: 10 }}>
        <dl className="kv-list">
          <dt>Entity type</dt>
          <dd>{label(node.kind)}</dd>
          <dt>Value</dt>
          <dd className="mono">{node.label}</dd>
          {node.timestamp_utc && (
            <>
              <dt>Timestamp</dt>
              <dd className="mono">{node.timestamp_utc}</dd>
            </>
          )}
          {node.description && (
            <>
              <dt>Description</dt>
              <dd>{node.description}</dd>
            </>
          )}
        </dl>
        {node.evidence_id && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => openEvidenceById(node.evidence_id)}>
            Inspect source evidence
          </button>
        )}
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>Connected relationships ({relatedEdges.length})</div>
          <div style={{ display: 'grid', gap: 6 }}>
            {relatedEdges.map((edge) => {
              const other = nodesById[edge.source === node.id ? edge.target : edge.source];
              return (
                <div key={edge.id} className="section-block" style={{ padding: 8, fontSize: 12 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6 }}>
                    <strong>{edge.label}</strong>
                    <StatusBadge
                      value={edge.relationship_type}
                      tone={edge.relationship_type === 'inferred_association' ? 'warning' : 'info'}
                    />
                  </div>
                  <div className="muted" style={{ marginTop: 2 }}>
                    {other ? `${label(other.kind)}: ${other.label}` : 'Entity'}
                  </div>
                  <div style={{ display: 'flex', gap: 6, marginTop: 4, flexWrap: 'wrap' }}>
                    {edge.evidence_ids?.map((eid) => (
                      <button key={eid} type="button" className="table-link mono" style={{ fontSize: 11 }} onClick={() => openEvidenceById(eid)}>
                        Open {eid.slice(0, 8)}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }
  const { edge, nodesById } = item;
  const src = nodesById[edge.source];
  const tgt = nodesById[edge.target];
  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <StatusBadge
        value={edge.relationship_type}
        tone={edge.relationship_type === 'inferred_association' ? 'warning' : 'info'}
      />
      <dl className="kv-list">
        <dt>Relationship</dt>
        <dd>{edge.label}</dd>
        <dt>Source entity</dt>
        <dd className="mono">{src ? `${label(src.kind)}: ${src.label}` : edge.source}</dd>
        <dt>Target entity</dt>
        <dd className="mono">{tgt ? `${label(tgt.kind)}: ${tgt.label}` : edge.target}</dd>
        <dt>Supporting events</dt>
        <dd className="mono">{edge.event_ids?.length || 0}</dd>
      </dl>
      <div>
        <div className="muted" style={{ marginBottom: 4 }}>Supporting evidence</div>
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {edge.evidence_ids?.map((eid) => (
            <button key={eid} type="button" className="btn btn-secondary btn-sm mono" onClick={() => openEvidenceById(eid)}>
              Inspect {eid.slice(0, 8)}
            </button>
          ))}
        </div>
      </div>
      <div className="notice-bar">
        {edge.relationship_type === 'inferred_association'
          ? 'Inferred associations summarize co-occurring entities and do not establish causation.'
          : 'Observed edges are directly backed by the linked source records.'}
      </div>
    </div>
  );
}

export function InspectorDrawer() {
  const { inspector, closeInspector } = useInvestigation();
  if (!inspector) return null;

  const titleMap = {
    evidence: inspector.data?.original_filename || 'Evidence item',
    event: inspector.data?.details?.event_id || 'Forensic event',
    finding: inspector.data?.finding_id || 'Forensic finding',
    recommendation: `Source: ${label(inspector.data?.source_type)}`,
    graph_node: inspector.data?.node?.label || 'Graph entity',
    graph_edge: inspector.data?.edge?.label || 'Graph relationship',
  };

  return (
    <aside className="inspector-pane" aria-label="Contextual record inspector">
      <div className="inspector-header">
        <div style={{ minWidth: 0 }}>
          <div className="muted" style={{ fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.06em' }}>
            {label(inspector.type)} inspector
          </div>
          <h3 style={{ marginTop: 2, overflowWrap: 'anywhere' }}>{titleMap[inspector.type] || 'Inspector'}</h3>
        </div>
        <button type="button" className="btn btn-secondary btn-sm" onClick={closeInspector}>
          Close
        </button>
      </div>
      <div className="inspector-body">
        {inspector.type === 'evidence' && <EvidenceInspectorBody item={inspector.data} />}
        {inspector.type === 'event' && <EventInspectorBody event={inspector.data} />}
        {inspector.type === 'finding' && <FindingInspectorBody finding={inspector.data} />}
        {inspector.type === 'recommendation' && <RecommendationInspectorBody rec={inspector.data} />}
        {(inspector.type === 'graph_node' || inspector.type === 'graph_edge') && (
          <GraphElementInspectorBody type={inspector.type} item={inspector.data} />
        )}
      </div>
    </aside>
  );
}
