import React, { Suspense, lazy, useEffect, useMemo, useState } from 'react';
import axios from 'axios';
import { fetchGraph } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { TimeHistogram } from '../components/timeline/TimeHistogram.jsx';
import { formatUtc, label } from '../utils/format.js';

const EvidenceGraph = lazy(() => import('../components/timeline/EvidenceGraph.jsx'));

function relatedEntityText(e) {
  const d = e.details || {};
  if (e.source_type === 'authentication') return d.source_ip || d.session_id || '—';
  if (e.source_type === 'file_activity') return d.file_name || d.job_id || '—';
  if (e.source_type === 'network') return d.destination_ip || d.source_ip || '—';
  return '—';
}

export default function IncidentExplorer() {
  const { id, workspace, inspector, openInspector, openEvidenceById } = useInvestigation();
  const [tab, setTab] = useState('timeline');
  const [graph, setGraph] = useState(null);
  const [graphError, setGraphError] = useState('');
  const [includeBackgroundGraph, setIncludeBackgroundGraph] = useState(false);

  // Timeline filters
  const [search, setSearch] = useState('');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [typeFilter, setTypeFilter] = useState('all');
  const [hostFilter, setHostFilter] = useState('');
  const [accountFilter, setAccountFilter] = useState('');
  const [validFilter, setValidFilter] = useState('all');
  const [relevanceFilter, setRelevanceFilter] = useState('all');
  const [startFilter, setStartFilter] = useState('');
  const [endFilter, setEndFilter] = useState('');
  const [binRange, setBinRange] = useState(null);
  const [showAppActivity, setShowAppActivity] = useState(false);

  // Application activity (separate from forensic timeline)
  const [appActivity, setAppActivity] = useState([]);

  // Replay state
  const [playing, setPlaying] = useState(false);
  const [step, setStep] = useState(0);
  const [speed, setSpeed] = useState(1);
  const [replayIncludeBackground, setReplayIncludeBackground] = useState(false);

  useEffect(() => {
    setSearch('');
    setSourceFilter('all');
    setTypeFilter('all');
    setHostFilter('');
    setAccountFilter('');
    setValidFilter('all');
    setRelevanceFilter('all');
    setStartFilter('');
    setEndFilter('');
    setBinRange(null);
    setPlaying(false);
    setStep(0);
    setGraph(null);
    setGraphError('');
  }, [id, workspace?.workspace_revision]);

  useEffect(() => {
    if (!workspace) {
      setAppActivity([]);
      return;
    }
    const items = [
      ...(workspace.history || []).map((h, i) => ({
        id: `hist-${i}`,
        time: h.timestamp,
        kind: 'Investigation iteration',
        detail: `${label(h.result?.status)} · Entropy ${h.result?.entropy_bits?.toFixed(3)} bits`,
      })),
      ...(workspace.case?.case_metadata?.response_activity || []).map((a, i) => ({
        id: `resp-${i}`,
        time: a.timestamp,
        kind: a.kind,
        detail: a.description,
      })),
      ...(workspace.review?.timestamp
        ? [
            {
              id: 'review',
              time: workspace.review.timestamp,
              kind: 'Investigator review',
              detail: `${label(workspace.review.conclusion)} (${workspace.review.fresh ? 'current' : 'outdated'})`,
            },
          ]
        : []),
    ].sort((a, b) => a.time.localeCompare(b.time));
    setAppActivity(items);
  }, [workspace]);

  // Fetch graph only when Graph or Replay tab is active
  useEffect(() => {
    if (!id || !workspace || tab === 'timeline') return;
    const controller = new AbortController();
    setGraphError('');
    fetchGraph(id, includeBackgroundGraph || (tab === 'replay' && replayIncludeBackground), controller.signal)
      .then((r) => setGraph(r.data))
      .catch((e) => {
        if (!axios.isCancel(e)) setGraphError('Could not load evidence graph.');
      });
    return () => controller.abort();
  }, [id, workspace?.workspace_revision, tab, includeBackgroundGraph, replayIncludeBackground]);

  const timeline = workspace?.timeline || [];

  const replayEvents = useMemo(() => {
    return timeline.filter(
      (e) => e.valid && (replayIncludeBackground || e.relevance_level !== 'background')
    );
  }, [timeline, replayIncludeBackground]);

  useEffect(() => {
    if (!playing || tab !== 'replay' || !replayEvents.length) return;
    if (step >= replayEvents.length) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => setStep((s) => s + 1), 1400 / speed);
    return () => clearTimeout(timer);
  }, [playing, tab, step, replayEvents.length, speed]);

  if (!id || !workspace) {
    return (
      <div className="section-block">
        <h2>Incident Explorer</h2>
        <p className="muted" style={{ marginTop: 4 }}>Select or load a case to inspect reconstructed events, entity relationships, and replay.</p>
      </div>
    );
  }

  const eventTypes = [...new Set(timeline.map((e) => `${e.source_type}:${e.details.status || e.details.operation || e.details.direction || 'unknown'}`))].sort();

  const filteredEvents = timeline.filter((e) => {
    const t = Date.parse(e.timestamp_utc);
    if (sourceFilter !== 'all' && e.source_type !== sourceFilter) return false;
    if (typeFilter !== 'all' && `${e.source_type}:${e.details.status || e.details.operation || e.details.direction || 'unknown'}` !== typeFilter) return false;
    if (hostFilter && !String(e.details?.hostname || '').toLowerCase().includes(hostFilter.toLowerCase())) return false;
    if (accountFilter && !String(e.details?.username || '').toLowerCase().includes(accountFilter.toLowerCase())) return false;
    if (validFilter === 'valid' && !e.valid) return false;
    if (validFilter === 'invalid' && e.valid) return false;
    if (relevanceFilter === 'relevant' && e.relevance_level === 'background') return false;
    if (['directly_relevant', 'contextually_relevant', 'background'].includes(relevanceFilter) && e.relevance_level !== relevanceFilter) return false;
    if (startFilter && t < Date.parse(startFilter)) return false;
    if (endFilter && t > Date.parse(endFilter)) return false;
    if (binRange && (t < binRange.start || t > binRange.end)) return false;
    if (search) {
      const hay = `${e.description} ${e.details?.event_id} ${e.hostname || ''} ${e.username || ''} ${e.source_ip || ''} ${e.destination_ip || ''} ${e.details?.file_name || ''}`.toLowerCase();
      if (!hay.includes(search.toLowerCase())) return false;
    }
    return true;
  });

  const changeTab = (next) => {
    if (next !== 'replay') setPlaying(false);
    setTab(next);
  };

  const currentReplay = step > 0 ? replayEvents[step - 1] : null;
  const selectedEventId = inspector?.type === 'event' ? inspector.data?.id : null;

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="page-header">
        <div>
          <h1>Incident Explorer</h1>
          <p className="muted">Forensic timeline, entity-centered graph, and chronological replay. Shared attributes do not prove causation.</p>
        </div>
        <div className="page-header-actions">
          <label className="check-row" style={{ fontSize: 12 }}>
            <input type="checkbox" checked={showAppActivity} onChange={(e) => setShowAppActivity(e.target.checked)} />
            Show application activity ({appActivity.length})
          </label>
        </div>
      </div>

      <div className="tabs-bar" role="tablist">
        {['timeline', 'graph', 'replay'].map((t) => (
          <button
            key={t}
            type="button"
            role="tab"
            aria-selected={tab === t}
            className={`tab-btn ${tab === t ? 'active' : ''}`}
            onClick={() => changeTab(t)}
          >
            {t === 'timeline' ? 'Timeline' : t === 'graph' ? 'Evidence Graph' : 'Incident Replay'}
          </button>
        ))}
      </div>

      {tab === 'timeline' && (
        <div style={{ display: 'grid', gap: 10 }}>
          <div className="filter-toolbar">
            <input
              className="input grow"
              aria-label="Search events"
              placeholder="Search event, description, host, account, IP…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select className="select" aria-label="Evidence category" value={sourceFilter} onChange={(e) => setSourceFilter(e.target.value)}>
              <option value="all">All categories</option>
              <option value="authentication">Authentication</option>
              <option value="file_activity">File activity</option>
              <option value="network">Network</option>
            </select>
            <select className="select" aria-label="Event type" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="all">All event types</option>
              {eventTypes.map((t) => (
                <option key={t} value={t}>{label(t.replace(':', ' · '))}</option>
              ))}
            </select>
            <input className="input" style={{ width: 110 }} aria-label="Filter host" placeholder="Host" value={hostFilter} onChange={(e) => setHostFilter(e.target.value)} />
            <input className="input" style={{ width: 115 }} aria-label="Filter account" placeholder="Account" value={accountFilter} onChange={(e) => setAccountFilter(e.target.value)} />
            <select className="select" aria-label="Filter relevance" value={relevanceFilter} onChange={(e) => setRelevanceFilter(e.target.value)}>
              <option value="all">All relevance</option>
              <option value="relevant">Relevant (direct + contextual)</option>
              <option value="directly_relevant">Directly relevant</option>
              <option value="contextually_relevant">Contextually relevant</option>
              <option value="background">Background</option>
            </select>
            <select className="select" aria-label="Filter validity" value={validFilter} onChange={(e) => setValidFilter(e.target.value)}>
              <option value="all">All validity</option>
              <option value="valid">Valid only</option>
              <option value="invalid">Integrity failure</option>
            </select>
            <input className="input" aria-label="Start time" type="datetime-local" value={startFilter} onChange={(e) => setStartFilter(e.target.value)} />
            <input className="input" aria-label="End time" type="datetime-local" value={endFilter} onChange={(e) => setEndFilter(e.target.value)} />
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setSearch('');
                setSourceFilter('all');
                setTypeFilter('all');
                setHostFilter('');
                setAccountFilter('');
                setValidFilter('all');
                setRelevanceFilter('all');
                setStartFilter('');
                setEndFilter('');
                setBinRange(null);
              }}
            >
              Clear filters
            </button>
          </div>

          <TimeHistogram events={timeline} activeRange={binRange} onSelectRange={setBinRange} />

          <div className="table-wrap" style={{ maxHeight: 460 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>UTC Timestamp</th>
                  <th>Event</th>
                  <th>Account</th>
                  <th>Host</th>
                  <th>Related entity</th>
                  <th>Evidence ref</th>
                  <th>Relevance</th>
                  <th>Integrity</th>
                </tr>
              </thead>
              <tbody>
                {filteredEvents.map((e) => (
                  <tr key={e.id} className={selectedEventId === e.id ? 'selected-row' : ''}>
                    <td className="mono">{formatUtc(e.timestamp_utc)}</td>
                    <td>
                      <button type="button" className="table-link" onClick={() => openInspector('event', e)}>
                        {e.description || `${label(e.source_type)} · ${e.details?.event_id}`}
                      </button>
                      <div className="muted mono" style={{ fontSize: 10 }}>
                        {e.details?.event_id} · {e.raw_reference}
                      </div>
                    </td>
                    <td className="mono">{e.username || '—'}</td>
                    <td className="mono">{e.hostname || '—'}</td>
                    <td className="mono">{relatedEntityText(e)}</td>
                    <td>
                      <button type="button" className="table-link mono" onClick={() => openEvidenceById(e.evidence_id)}>
                        {e.evidence_display_id || e.evidence_id.slice(0, 8)}
                      </button>
                    </td>
                    <td>
                      <StatusBadge value={e.relevance_level || 'directly_relevant'} />
                    </td>
                    <td>
                      <StatusBadge value={e.valid ? 'VERIFIED' : 'INVALID'} tone={e.valid ? 'success' : 'danger'} text={e.valid ? 'Valid' : 'Invalid'} />
                    </td>
                  </tr>
                ))}
                {!filteredEvents.length && (
                  <tr>
                    <td colSpan={8} className="muted" style={{ textAlign: 'center', padding: 20 }}>
                      No forensic events match the current filter criteria.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {showAppActivity && (
            <section className="section-block">
              <div className="section-header">
                <h3>Application &amp; investigator activity (separated from incident events)</h3>
              </div>
              {appActivity.length ? (
                <div className="table-wrap" style={{ maxHeight: 200 }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Timestamp</th>
                        <th>Activity</th>
                        <th>Details</th>
                      </tr>
                    </thead>
                    <tbody>
                      {appActivity.map((a) => (
                        <tr key={a.id}>
                          <td className="mono">{formatUtc(a.time)}</td>
                          <td>{a.kind}</td>
                          <td>{a.detail}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted">No application activity recorded yet.</p>
              )}
            </section>
          )}
        </div>
      )}

      {tab === 'graph' && (
        <div style={{ display: 'grid', gap: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
            <label className="check-row" style={{ fontSize: 12 }}>
              <input
                type="checkbox"
                checked={includeBackgroundGraph}
                onChange={(e) => setIncludeBackgroundGraph(e.target.checked)}
              />
              Include background events outside case scope
            </label>
            <span className="muted" style={{ fontSize: 11 }}>
              Click any entity node or edge to inspect source evidence references.
            </span>
          </div>
          {graphError ? (
            <div className="notice-bar danger">{graphError}</div>
          ) : (
            <Suspense fallback={<div className="loading-skeleton">Loading evidence graph…</div>}>
              <EvidenceGraph graph={graph} />
            </Suspense>
          )}
        </div>
      )}

      {tab === 'replay' && (
        <div style={{ display: 'grid', gap: 10 }}>
          <div className="filter-toolbar">
            <button
              type="button"
              className="btn btn-sm"
              disabled={!replayEvents.length}
              onClick={() => {
                if (playing) {
                  setPlaying(false);
                } else {
                  if (step === 0 || step >= replayEvents.length) setStep(1);
                  setPlaying(true);
                }
              }}
            >
              {playing ? 'Pause' : step >= replayEvents.length && step > 0 ? 'Replay' : 'Play'}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!replayEvents.length || step === 0}
              onClick={() => {
                setPlaying(false);
                setStep((s) => Math.max(0, s - 1));
              }}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!replayEvents.length || step >= replayEvents.length}
              onClick={() => {
                setPlaying(false);
                setStep((s) => Math.min(replayEvents.length, s + 1));
              }}
            >
              Next
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              disabled={!replayEvents.length}
              onClick={() => {
                setPlaying(false);
                setStep(0);
              }}
            >
              Reset replay
            </button>
            <span className="mono" style={{ fontSize: 12 }} aria-live="polite">
              {step} / {replayEvents.length} events
            </span>
            <label className="check-row" style={{ fontSize: 12 }}>
              Speed
              <select className="select" value={speed} onChange={(e) => setSpeed(Number(e.target.value))}>
                <option value="0.5">0.5×</option>
                <option value="1">1×</option>
                <option value="2">2×</option>
              </select>
            </label>
            <label className="check-row" style={{ fontSize: 12, marginLeft: 'auto' }}>
              <input
                type="checkbox"
                checked={replayIncludeBackground}
                onChange={(e) => {
                  setPlaying(false);
                  setStep(0);
                  setReplayIncludeBackground(e.target.checked);
                }}
              />
              Include background
            </label>
          </div>

          <input
            type="range"
            aria-label="Replay position"
            min="0"
            max={replayEvents.length}
            value={step}
            onChange={(e) => {
              setPlaying(false);
              setStep(Number(e.target.value));
            }}
            style={{ width: '100%', accentColor: 'var(--accent-primary)' }}
          />

          {graphError ? (
            <div className="notice-bar danger">{graphError}</div>
          ) : !replayEvents.length ? (
            <p className="muted">No valid forensic events available for replay.</p>
          ) : (
            <>
              <Suspense fallback={<div className="loading-skeleton">Loading entity graph…</div>}>
                <EvidenceGraph graph={graph} replayEvents={replayEvents} replayStep={step} />
              </Suspense>
              <div className="section-block" aria-live="polite">
                {currentReplay ? (
                  <div style={{ display: 'grid', gap: 6 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                      <h3>
                        {label(currentReplay.source_type)} · {currentReplay.details?.event_id}
                      </h3>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <StatusBadge value={currentReplay.relevance_level} />
                        <button type="button" className="table-link mono" onClick={() => openEvidenceById(currentReplay.evidence_id)}>
                          {currentReplay.evidence_display_id} ({currentReplay.raw_reference})
                        </button>
                      </div>
                    </div>
                    <p>{currentReplay.description}</p>
                    <div className="muted">
                      <span className="mono">{formatUtc(currentReplay.timestamp_utc)}</span> · {currentReplay.relevance_explanation}
                    </div>
                  </div>
                ) : (
                  <p className="muted">Press Play or Next to step chronologically through verified forensic events.</p>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
