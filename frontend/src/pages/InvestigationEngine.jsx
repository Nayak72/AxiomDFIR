import React, { Suspense, lazy, useEffect, useState } from 'react';
import { RefreshCw, SlidersHorizontal } from 'lucide-react';
import { api } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { HelpTip } from '../components/common/HelpTip.jsx';
import { Modal } from '../components/common/Modal.jsx';
import { ProbabilityBars } from '../components/investigation/ProbabilityBars.jsx';
import { CalculationInspector } from '../components/investigation/CalculationInspector.jsx';
import { formatUtc, label, leadingText, pct, sourceStatusLabel, sourceStatusTone } from '../utils/format.js';

const EntropyHistory = lazy(() =>
  import('../components/reports/ResearchCharts.jsx').then((m) => ({ default: m.EntropyHistory }))
);

export default function InvestigationEngine() {
  const {
    id,
    workspace,
    act,
    mutating,
    openInspector,
    openEvidenceById,
    openRegisterModal,
  } = useInvestigation();
  const [tab, setTab] = useState('assessment');
  const [sourceDrawer, setSourceDrawer] = useState(false);
  const [sourceDraft, setSourceDraft] = useState(null);

  useEffect(() => {
    if (workspace?.case?.sources) {
      setSourceDraft(JSON.parse(JSON.stringify(workspace.case.sources)));
    }
  }, [workspace?.case?.sources]);

  if (!id || !workspace) {
    return (
      <div className="section-block">
        <h2>Investigation Engine</h2>
        <p className="muted" style={{ marginTop: 4 }}>Select or create a case to evaluate competing hypotheses and rank evidence sources.</p>
      </div>
    );
  }

  const r = workspace.investigation;
  const isDemo = Boolean(workspace.case?.scenario);
  const sources = workspace.source_states || {};
  const ranks = r.recommendations || [];
  const rankBySource = Object.fromEntries(ranks.map((x) => [x.source_type, x]));
  const topRecSource = ranks[0]?.source_type;
  const history = workspace.history || [];

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="page-header">
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <h1>Investigation Engine</h1>
            <StatusBadge value={r.status} />
          </div>
          <p className="muted">Categorical Bayesian assessment, rule-linked findings, and expected information gain ranking.</p>
        </div>
        <div className="page-header-actions">
          <button type="button" className="btn btn-secondary" onClick={() => setSourceDrawer(true)}>
            <SlidersHorizontal size={14} /> Source configuration
          </button>
          <button
            type="button"
            className="btn"
            disabled={mutating}
            onClick={() => act(() => api.post(`/cases/${id}/investigate`), 'Investigation recalculated.')}
          >
            <RefreshCw size={14} /> Recalculate
          </button>
        </div>
      </div>

      <div className="tabs-bar" role="tablist">
        {[
          ['assessment', 'Assessment'],
          ['findings', `Evidence Findings (${r.findings?.length || 0})`],
          ['ranking', 'Evidence Ranking'],
          ['history', `Investigation History (${history.length})`],
        ].map(([key, title]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            className={`tab-btn ${tab === key ? 'active' : ''}`}
            onClick={() => setTab(key)}
          >
            {title}
          </button>
        ))}
      </div>

      {tab === 'assessment' && (
        <div style={{ display: 'grid', gap: 12 }}>
          <div className="metric-strip">
            <div className="metric-cell">
              <div className="metric-label">Assessment status</div>
              <div className="metric-value" style={{ fontSize: 14 }}>{label(r.status)}</div>
              <div className="metric-sub mono">Rev {r.assessment_revision}</div>
            </div>
            <div className="metric-cell">
              <div className="metric-label">Leading explanation</div>
              <div className="metric-value" style={{ fontSize: 14, textTransform: 'capitalize' }}>{leadingText(r)}</div>
              <div className="metric-sub mono">{pct(Math.max(...Object.values(r.posterior)))} support</div>
            </div>
            <div className="metric-cell">
              <div className="metric-label">Current uncertainty</div>
              <div className="metric-value mono">{r.entropy_bits.toFixed(3)} bits</div>
              <div className="metric-sub">Review threshold: 80.0%</div>
            </div>
            <div className="metric-cell">
              <div className="metric-label">Contradiction review</div>
              <div className="metric-value" style={{ fontSize: 14 }}>
                {r.contradiction_present ? 'Active contradiction' : 'None detected'}
              </div>
              <div className="metric-sub">
                {r.checkpoint?.file_corroboration_pending ? 'Corroboration pending' : 'No pending corroboration'}
              </div>
            </div>
          </div>

          {r.status === 'INCONCLUSIVE' && (
            <div className="notice-bar warning">
              Current observations do not satisfy the 80.0% support threshold or minimum informative evidence requirements without unresolved contradictions.
            </div>
          )}
          {r.status === 'QUALIFIED_REVIEW_READY' && (
            <div className="notice-bar warning">
              Numerical support threshold is met ({pct(Math.max(...Object.values(r.posterior)))}), but an active contradiction requires structured disposition with supporting evidence in Response &amp; Report.
            </div>
          )}

          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Hypothesis probability distribution</h2>
                <p>Illustrative likelihoods only; support is not a probability of guilt.</p>
              </div>
            </div>
            <ProbabilityBars result={r} />
          </section>

          <details className="section-block">
            <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>
              Mathematical explanation &amp; calculation inspector
            </summary>
            <div style={{ marginTop: 10 }}>
              <CalculationInspector result={r} />
            </div>
          </details>
        </div>
      )}

      {tab === 'findings' && (
        <div style={{ display: 'grid', gap: 12 }}>
          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Structured forensic findings</h2>
                <p>Select a finding to inspect triggering source records, evidence links, and methodological limitations.</p>
              </div>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Finding ID</th>
                    <th>Rule</th>
                    <th>Source</th>
                    <th>Outcome</th>
                    <th>Relevance</th>
                    <th>Evidence</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {(r.findings || []).map((f) => (
                    <tr key={f.finding_id}>
                      <td className="mono">{f.finding_id}</td>
                      <td className="mono">{f.rule_id}</td>
                      <td>{label(f.source_type)}</td>
                      <td>
                        <button type="button" className="table-link" onClick={() => openInspector('finding', f)}>
                          {f.title}
                        </button>
                      </td>
                      <td>{label(f.relevance_level)}</td>
                      <td>
                        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                          {f.evidence_ids?.map((eid) => {
                            const ref = f.source_references?.find((x) => x.evidence_id === eid);
                            return (
                              <button key={eid} type="button" className="table-link mono" onClick={() => openEvidenceById(eid)}>
                                {ref?.evidence_display_id || eid.slice(0, 8)}
                              </button>
                            );
                          })}
                          {!f.evidence_ids?.length && '—'}
                        </div>
                      </td>
                      <td>
                        <StatusBadge value={f.status === 'unknown' ? 'INCONCLUSIVE' : 'VERIFIED'} text={f.status} />
                      </td>
                    </tr>
                  ))}
                  {!r.findings?.length && (
                    <tr>
                      <td colSpan={7} className="muted" style={{ textAlign: 'center', padding: 16 }}>
                        No relevant findings recorded yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Evidence reasoning matrix</h2>
                <p>Category likelihood vectors and contradiction flags relative to leading explanation.</p>
              </div>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Observation</th>
                    <th>Favored explanation</th>
                    <th>Account compromise</th>
                    <th>Insider misuse</th>
                    <th>Authorized backup</th>
                    <th>Contradiction</th>
                  </tr>
                </thead>
                <tbody>
                  {(r.matrix || []).map((m) => (
                    <tr key={m.source}>
                      <td>{label(m.outcome)}</td>
                      <td>{m.favored_hypotheses?.map(label).join(' / ') || 'None'}</td>
                      <td className="mono">{m.likelihoods.account_compromise.toFixed(2)}</td>
                      <td className="mono">{m.likelihoods.insider_misuse.toFixed(2)}</td>
                      <td className="mono">{m.likelihoods.authorized_backup.toFixed(2)}</td>
                      <td>
                        <StatusBadge
                          value={m.contradiction ? 'Potential contradiction' : 'Consistent'}
                          tone={m.contradiction ? 'warning' : 'success'}
                        />
                      </td>
                    </tr>
                  ))}
                  {!r.matrix?.length && (
                    <tr>
                      <td colSpan={6} className="muted" style={{ textAlign: 'center', padding: 16 }}>
                        No informative observations in matrix yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {tab === 'ranking' && (
        <div style={{ display: 'grid', gap: 12 }}>
          <div className="filter-toolbar">
            <label className="check-row" style={{ fontSize: 12 }}>
              <span>Ranking mode</span>
              <HelpTip
                label="Explain ranking mode"
                text="Cost-aware ranking divides expected information gain by (1 + cost/10). Information-gain-only ignores modeled collection minutes."
              />
              <select
                className="select"
                value={workspace.case.case_metadata?.cost_aware === false ? 'information' : 'cost'}
                onChange={(e) =>
                  act(
                    () => api.patch(`/cases/${id}`, { cost_aware: e.target.value === 'cost' }),
                    'Ranking mode updated.'
                  )
                }
              >
                <option value="cost">Information gain and cost</option>
                <option value="information">Information gain only</option>
              </select>
            </label>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Evidence source</th>
                  <th>Source state</th>
                  <th>Avail.</th>
                  <th>Auth.</th>
                  <th>Info gain</th>
                  <th>Cost</th>
                  <th>Priority</th>
                  <th>Contradiction risk</th>
                  <th>Acquisition / Controls</th>
                </tr>
              </thead>
              <tbody>
                {['authentication', 'file_activity', 'network']
                  .sort((a, b) => (rankBySource[b]?.priority_score ?? -1) - (rankBySource[a]?.priority_score ?? -1))
                  .map((src) => {
                    const st = sources[src];
                    const rec = rankBySource[src];
                    const isTop = topRecSource === src;
                    return (
                      <tr key={src} className={isTop ? 'selected-row' : ''}>
                        <td>
                          {rec ? (
                            <button type="button" className="table-link" onClick={() => openInspector('recommendation', rec)}>
                              {label(src)} {isTop ? '(Recommended)' : ''}
                            </button>
                          ) : (
                            <strong>{label(src)}</strong>
                          )}
                          {rec?.recommendation_reason && (
                            <div className="muted" style={{ fontSize: 11 }}>{rec.recommendation_reason}</div>
                          )}
                        </td>
                        <td>
                          <StatusBadge value={sourceStatusLabel(st)} tone={sourceStatusTone(st)} />
                        </td>
                        <td>{st?.available ? 'Yes' : 'No'}</td>
                        <td>{st?.authorized ? 'Yes' : 'No'}</td>
                        <td className="mono">{rec ? `${rec.information_gain_bits.toFixed(3)} b` : '—'}</td>
                        <td className="mono">{st?.cost ?? '—'} m</td>
                        <td className="mono">{rec ? rec.priority_score.toFixed(3) : '—'}</td>
                        <td className="mono">
                          {rec
                            ? rec.potential_contradiction_risk == null
                              ? 'Tied'
                              : pct(rec.potential_contradiction_risk)
                            : '—'}
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                            {rec && isDemo && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                disabled={mutating}
                                onClick={() =>
                                  act(
                                    () =>
                                      api.post(`/demo/${id}/release-evidence`, {
                                        source_type: src,
                                        acquisition_mode: isTop ? 'recommended' : 'manual',
                                      }),
                                    `Released ${label(src)}.`
                                  )
                                }
                              >
                                Release {label(src)}
                              </button>
                            )}
                            {rec && !isDemo && (
                              <button type="button" className="btn btn-sm" onClick={() => openRegisterModal(src)}>
                                Register {label(src)}
                              </button>
                            )}
                            {st?.examination_status === 'examined_inconclusive' && (
                              <button
                                type="button"
                                className="btn btn-secondary btn-sm"
                                disabled={mutating}
                                onClick={() =>
                                  act(
                                    () =>
                                      api.patch(`/cases/${id}/sources`, {
                                        [src]: {
                                          supplementary_available: !st.supplementary_available,
                                          no_additional_evidence: false,
                                        },
                                      }),
                                    'Updated supplementary availability.'
                                  )
                                }
                              >
                                {st.supplementary_available ? 'Cancel supplement' : 'Mark improved source'}
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'history' && (
        <div style={{ display: 'grid', gap: 12 }}>
          {history.length > 0 && (
            <section className="section-block">
              <div className="section-header">
                <h3>Posterior &amp; entropy progression</h3>
              </div>
              <Suspense fallback={<div className="loading-skeleton">Loading history charts…</div>}>
                <EntropyHistory history={history} />
              </Suspense>
            </section>
          )}
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Timestamp</th>
                  <th>Status</th>
                  <th>Leading</th>
                  <th>Support</th>
                  <th>Entropy</th>
                  <th>Delta</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h, i) => {
                  const prev = history[i - 1]?.result;
                  const delta = prev ? h.result.entropy_bits - prev.entropy_bits : null;
                  return (
                    <tr key={`${h.timestamp}-${i}`}>
                      <td className="mono">{i + 1}</td>
                      <td className="mono">{formatUtc(h.timestamp)}</td>
                      <td><StatusBadge value={h.result.status} /></td>
                      <td>{leadingText(h.result)}</td>
                      <td className="mono">{pct(Math.max(...Object.values(h.result.posterior)))}</td>
                      <td className="mono">{h.result.entropy_bits.toFixed(3)} bits</td>
                      <td className="mono">
                        {delta === null ? '—' : `${delta >= 0 ? '+' : ''}${delta.toFixed(3)}`}
                      </td>
                    </tr>
                  );
                })}
                {!history.length && (
                  <tr>
                    <td colSpan={7} className="muted" style={{ textAlign: 'center', padding: 16 }}>
                      No investigation iterations recorded yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {sourceDrawer && sourceDraft && (
        <Modal title="Case source availability, authorization & modeled costs" onClose={() => setSourceDrawer(false)} maxWidth={620}>
          <div style={{ display: 'grid', gap: 10 }}>
            <p className="muted">
              Changes enforce authorization across both manual uploads and demo acquisition. Disabling future collection never discards already verified evidence.
            </p>
            {Object.entries(sourceDraft).map(([src, conf]) => (
              <div key={src} className="section-block" style={{ display: 'grid', gridTemplateColumns: '1.2fr auto auto 80px', gap: 10, alignItems: 'center', padding: 10 }}>
                <strong>{label(src)}</strong>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={conf.available}
                    onChange={(e) => setSourceDraft({ ...sourceDraft, [src]: { ...conf, available: e.target.checked } })}
                  />
                  Available
                </label>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={conf.authorized}
                    onChange={(e) => setSourceDraft({ ...sourceDraft, [src]: { ...conf, authorized: e.target.checked } })}
                  />
                  Authorized
                </label>
                <input
                  type="number"
                  min="0"
                  max="10000"
                  aria-label={`${src} cost`}
                  className="input mono"
                  value={conf.cost}
                  onChange={(e) => setSourceDraft({ ...sourceDraft, [src]: { ...conf, cost: Number(e.target.value) } })}
                />
              </div>
            ))}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn btn-secondary" onClick={() => setSourceDrawer(false)}>Cancel</button>
              <button
                type="button"
                className="btn"
                disabled={mutating}
                onClick={async () => {
                  const ok = await act(() => api.patch(`/cases/${id}/sources`, sourceDraft), 'Source settings saved.');
                  if (ok) setSourceDrawer(false);
                }}
              >
                Save source settings
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
