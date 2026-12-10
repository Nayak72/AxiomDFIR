import React, { useEffect, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import { ArrowRight, Plus, ShieldCheck } from 'lucide-react';
import { api } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { HelpTip } from '../components/common/HelpTip.jsx';
import { ProbabilityBars } from '../components/investigation/ProbabilityBars.jsx';
import { formatUtc, label, leadingText, pct, sourceStatusLabel, sourceStatusTone } from '../utils/format.js';

function ScopeEditor({ caseData }) {
  const { id, act, mutating } = useInvestigation();
  const meta = caseData.case_metadata || {};
  const [investigator, setInvestigator] = useState(meta.investigator || '');
  const [severity, setSeverity] = useState(meta.severity || 'medium');
  const [scope, setScope] = useState(meta.scope || {});

  useEffect(() => {
    const nextMeta = caseData.case_metadata || {};
    setInvestigator(nextMeta.investigator || '');
    setSeverity(nextMeta.severity || 'medium');
    setScope(nextMeta.scope || {});
  }, [caseData]);

  const fields = [
    ['target_hostname', 'Target hostname'],
    ['account', 'Relevant account'],
    ['destination_ip', 'Destination IP'],
    ['start_time', 'Start time (ISO 8601 UTC)'],
    ['end_time', 'End time (ISO 8601 UTC)'],
  ];

  return (
    <details className="section-block">
      <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>
        Investigation scope &amp; case metadata
      </summary>
      <form
        className="form-grid"
        style={{ marginTop: 10 }}
        onSubmit={(e) => {
          e.preventDefault();
          act(() => api.patch(`/cases/${id}`, { investigator, severity, scope }), 'Scope and metadata saved.');
        }}
      >
        <div className="form-grid two">
          <label className="field">
            <span>Investigator</span>
            <input className="input" value={investigator} onChange={(e) => setInvestigator(e.target.value)} />
          </label>
          <label className="field">
            <span>Case severity</span>
            <select className="select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </label>
          {fields.map(([key, title]) => (
            <label className="field" key={key}>
              <span>{title}</span>
              <input
                className="input mono"
                value={scope[key] || ''}
                onChange={(e) => setScope({ ...scope, [key]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <p className="muted">
          All evidence remains preserved in the vault; only directly and contextually relevant records contribute to Bayesian reasoning.
        </p>
        <div>
          <button type="submit" className="btn btn-secondary" disabled={mutating}>
            Save case scope
          </button>
        </div>
      </form>
    </details>
  );
}

function getNextAction(workspace, navigate, openRegisterModal, openRecoverModal) {
  const inv = workspace.investigation;
  const activeEv = (workspace.evidence || []).filter((e) => e.is_active);
  const invalidItem = activeEv.find((e) => e.integrity_status !== 'VERIFIED');
  if (!activeEv.length) {
    return {
      label: 'Register initial evidence',
      detail: 'No active evidence is registered yet.',
      run: () => openRegisterModal('network'),
    };
  }
  if (invalidItem) {
    return {
      label: `Recover ${invalidItem.display_id || invalidItem.original_filename}`,
      detail: `Integrity failure (${invalidItem.integrity_status}) blocks affected observations.`,
      run: () => openRecoverModal(invalidItem),
    };
  }
  if (inv.recommendations?.length > 0) {
    const top = inv.recommendations[0];
    return {
      label: `Examine recommended ${label(top.source_type)}`,
      detail: `${top.information_gain_bits.toFixed(3)} bits expected information gain.`,
      run: () => navigate('/investigation'),
    };
  }
  if (inv.status === 'QUALIFIED_REVIEW_READY' && (!workspace.review || !workspace.review.fresh)) {
    return {
      label: 'Review contradictory findings',
      detail: 'Support threshold met with active contradictions requiring documented disposition.',
      run: () => navigate('/response?tab=review'),
    };
  }
  if (inv.status === 'READY_FOR_REVIEW' && (!workspace.review || !workspace.review.fresh)) {
    return {
      label: 'Record investigator review',
      detail: 'Sufficiency criteria satisfied; document investigator judgment.',
      run: () => navigate('/response?tab=review'),
    };
  }
  if (!workspace.response || !workspace.response.fresh) {
    return {
      label: 'Generate incident response plan',
      detail: 'Create an advisory containment and preservation checklist.',
      run: () => navigate('/response'),
    };
  }
  return {
    label: 'Preview & export forensic report',
    detail: 'Workspace reviewed and response plan current.',
    run: () => navigate('/response?tab=report'),
  };
}

function MentorGuide({ workspace }) {
  const navigate = useNavigate();
  const inv = workspace.investigation;
  const activeEv = (workspace.evidence || []).filter((e) => e.is_active);
  const hasVerifiedNet = activeEv.some((e) => e.source_type === 'network' && e.integrity_status === 'VERIFIED');
  const hasAddl = activeEv.some((e) => e.source_type !== 'network' && e.integrity_status === 'VERIFIED');
  const contradictionsResolved =
    !inv.contradiction_present ||
    workspace.review?.contradiction_dispositions?.some((d) => d.status === 'explained_with_supporting_evidence');

  const steps = [
    {
      step: 1,
      activity: 'Inspect initial evidence & integrity',
      concept: 'SHA-256 baseline verification (TrustLens)',
      result: hasVerifiedNet ? 'Network artifact verified' : 'Pending verification',
      done: hasVerifiedNet,
      actionLabel: 'Open Evidence Vault',
      to: '/evidence',
    },
    {
      step: 2,
      activity: 'Reconstruct timeline & entity graph',
      concept: 'Deterministic correlation & three-level scope (CrimeScene Twin)',
      result: `${(inv.directly_relevant_count || 0) + (inv.contextually_relevant_count || 0)} relevant events`,
      done: (workspace.timeline || []).length > 0,
      actionLabel: 'Open Incident Explorer',
      to: '/timeline',
    },
    {
      step: 3,
      activity: 'Examine adaptive evidence ranking',
      concept: 'Expected information gain & contradiction risk (Adaptive Engine)',
      result: inv.recommendations?.[0]
        ? `Top: ${label(inv.recommendations[0].source_type)} (${inv.recommendations[0].information_gain_bits.toFixed(3)} bits)`
        : 'All eligible sources examined',
      done: hasAddl || inv.recommendations?.length === 0,
      actionLabel: 'Open Investigation Engine',
      to: '/investigation',
    },
    {
      step: 4,
      activity: 'Evaluate contradictions & record review',
      concept: 'Model support vs. human-reviewed disposition (EvidenceGuard)',
      result: workspace.review?.fresh
        ? `Reviewed: ${label(workspace.review.conclusion)}`
        : inv.contradiction_present
        ? 'Contradiction requires disposition'
        : label(inv.status),
      done: Boolean(workspace.review?.fresh && contradictionsResolved),
      actionLabel: 'Open Findings Review',
      to: '/response?tab=review',
    },
    {
      step: 5,
      activity: 'Generate response checklist & PDF report',
      concept: 'Advisory proportionality & reproducible reporting',
      result: workspace.response?.fresh ? `Plan: ${workspace.response.priority}` : 'Response plan pending',
      done: Boolean(workspace.response?.fresh),
      actionLabel: 'Open Response & Report',
      to: '/response',
    },
  ];

  return (
    <details className="section-block" open>
      <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>
        Guided mentor demonstration (live case state)
      </summary>
      <p className="muted" style={{ marginTop: 4 }}>
        Each stage reflects actual case state. Acquire recommended sources in Investigation Engine or select sources manually to compare acquisition order.
      </p>
      <div className="table-wrap" style={{ marginTop: 10 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Investigation activity</th>
              <th>Academic concept</th>
              <th>Current state</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {steps.map((s) => (
              <tr key={s.step}>
                <td className="mono">{s.step}</td>
                <td style={{ fontWeight: 600 }}>{s.activity}</td>
                <td className="text-secondary">{s.concept}</td>
                <td>
                  <StatusBadge value={s.done ? 'Complete' : 'Pending'} tone={s.done ? 'success' : 'info'} text={s.result} />
                </td>
                <td>
                  <button type="button" className="table-link" onClick={() => navigate(s.to)}>
                    {s.actionLabel} →
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

export default function CaseOverview() {
  const navigate = useNavigate();
  const {
    cases,
    scenarios,
    id,
    setId,
    workspace,
    act,
    mutating,
    openCreateCase,
    openRegisterModal,
    openRecoverModal,
    openInspector,
  } = useInvestigation();
  const [scenario, setScenario] = useState('contradictory_evidence');

  const loadScenario = async () => {
    const res = await act(() => api.post('/demo/load', { scenario_id: scenario }), 'Controlled scenario loaded.');
    if (res?.data?.id) setId(res.data.id);
  };

  if (!id || !workspace) {
    return (
      <div style={{ display: 'grid', gap: 12 }}>
        <div className="page-header">
          <div>
            <h1>Case Overview</h1>
            <p className="muted">Select an active investigation, create a new case, or load a synthetic laboratory scenario.</p>
          </div>
          <div className="page-header-actions">
            <button type="button" className="btn" onClick={openCreateCase}>
              <Plus size={14} /> Create case
            </button>
          </div>
        </div>

        <div className="grid-2">
          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Explore a controlled scenario</h2>
                <p>Synthetic records flow through the exact same verification and Bayesian pipeline.</p>
              </div>
            </div>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <select
                className="select"
                style={{ flex: 1, minWidth: 200 }}
                aria-label="Controlled scenario"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
              >
                {scenarios.map((s) => (
                  <option key={s.scenario_id} value={s.scenario_id}>
                    {s.display_name}
                  </option>
                ))}
              </select>
              <button type="button" className="btn" disabled={mutating} onClick={loadScenario}>
                Load scenario
              </button>
            </div>
            {scenarios.find((s) => s.scenario_id === scenario)?.baseline_notes && (
              <p className="muted" style={{ marginTop: 8 }}>
                {scenarios.find((s) => s.scenario_id === scenario).baseline_notes}
              </p>
            )}
          </section>

          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Recent cases ({cases.length})</h2>
                <p>Open a stored local investigation.</p>
              </div>
            </div>
            {cases.length === 0 ? (
              <div style={{ padding: '16px 0', textAlign: 'center' }}>
                <ShieldCheck size={24} color="#77CDBB" />
                <p className="muted" style={{ marginTop: 6 }}>No cases recorded yet. Create a case or load a scenario.</p>
              </div>
            ) : (
              <div className="table-wrap" style={{ maxHeight: 220 }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Case</th>
                      <th>Investigator</th>
                      <th>Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cases.map((c) => (
                      <tr key={c.id}>
                        <td>
                          <button type="button" className="table-link" onClick={() => setId(c.id)}>
                            {c.name}
                          </button>
                        </td>
                        <td>{c.case_metadata?.investigator || '—'}</td>
                        <td className="mono">{formatUtc(c.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      </div>
    );
  }

  const cobj = workspace.case;
  const inv = workspace.investigation;
  const nextAction = getNextAction(workspace, navigate, openRegisterModal, openRecoverModal);
  const verifiedCats = new Set(
    workspace.evidence.filter((e) => e.is_active && e.integrity_status === 'VERIFIED').map((e) => e.source_type)
  ).size;
  const activeEv = workspace.evidence.filter((e) => e.is_active);
  const relevantCount = (inv.directly_relevant_count || 0) + (inv.contextually_relevant_count || 0);
  const scopeEntries = Object.entries(cobj.case_metadata?.scope || {}).filter(([, v]) => Boolean(v));

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="page-header">
        <div style={{ minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <h1>{cobj.name}</h1>
            <StatusBadge value={inv.status} />
            {cobj.scenario && <StatusBadge value="Synthetic scenario" tone="accent" />}
          </div>
          <p className="muted" style={{ marginTop: 3 }}>
            <span className="mono">{workspace.case_ref}</span> · Investigator: {cobj.case_metadata?.investigator || 'Not specified'} · Severity: {cobj.case_metadata?.severity || 'medium'}
            {scopeEntries.length > 0 && ` · Scope: ${scopeEntries.map(([k, v]) => `${k}=${v}`).join(', ')}`}
          </p>
        </div>

        <div className="page-header-actions">
          <select
            className="select"
            aria-label="Controlled scenario"
            value={scenario}
            onChange={(e) => setScenario(e.target.value)}
          >
            {scenarios.map((s) => (
              <option key={s.scenario_id} value={s.scenario_id}>
                {s.display_name}
              </option>
            ))}
          </select>
          <button type="button" className="btn btn-secondary" disabled={mutating} onClick={loadScenario}>
            Load scenario
          </button>
          <button type="button" className="btn" onClick={nextAction.run}>
            {nextAction.label} <ArrowRight size={14} />
          </button>
        </div>
      </div>

      {inv.integrity_warning && (
        <div className="notice-bar danger">
          <span>Active evidence integrity failure detected. Affected records are excluded from reasoning until verified or recovered.</span>
          <NavLink to="/evidence">Open Evidence Vault</NavLink>
        </div>
      )}

      <div className="metric-strip">
        <div className="metric-cell">
          <div className="metric-label">Active evidence</div>
          <div className="metric-value mono">{activeEv.length} items</div>
          <div className="metric-sub">{verifiedCats} of 3 categories verified</div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Relevant events</div>
          <div className="metric-value mono">{relevantCount}</div>
          <div className="metric-sub">
            {inv.directly_relevant_count || 0} direct · {inv.contextually_relevant_count || 0} contextual · {inv.background_count || 0} background
          </div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Model uncertainty</div>
          <div className="metric-value mono">{inv.entropy_bits.toFixed(3)} bits</div>
          <div className="metric-sub">Prior max: 1.585 bits</div>
        </div>
        <div className="metric-cell">
          <div className="metric-label">Leading explanation</div>
          <div className="metric-value" style={{ textTransform: 'capitalize' }}>{leadingText(inv)}</div>
          <div className="metric-sub mono">
            {pct(Math.max(...Object.values(inv.posterior)))} model support
          </div>
        </div>
      </div>

      <div className="notice-bar info">
        <div>
          <strong>Prioritized next action:</strong> {nextAction.label} — {nextAction.detail}
        </div>
        <button type="button" className="btn btn-sm" onClick={nextAction.run}>
          Proceed
        </button>
      </div>

      <div className="grid-2">
        <section className="section-block">
          <div className="section-header">
            <div>
              <h2>Key forensic findings</h2>
              <p>Click a finding to inspect triggering records and limitations.</p>
            </div>
            <NavLink to="/investigation" style={{ fontSize: 12 }}>All findings →</NavLink>
          </div>
          {inv.findings?.length ? (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Rule</th>
                    <th>Finding</th>
                    <th>Evidence</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {inv.findings.map((f) => (
                    <tr key={f.finding_id}>
                      <td className="mono">{f.rule_id}</td>
                      <td>
                        <button type="button" className="table-link" onClick={() => openInspector('finding', f)}>
                          {f.title}
                        </button>
                      </td>
                      <td className="mono">
                        {f.source_references?.length
                          ? [...new Set(f.source_references.map((r) => r.evidence_display_id || r.evidence_id?.slice(0, 8)))].join(', ')
                          : '—'}
                      </td>
                      <td>
                        <StatusBadge value={f.status === 'unknown' ? 'INCONCLUSIVE' : 'VERIFIED'} text={f.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="muted">No in-scope findings available yet.</p>
          )}
        </section>

        <section className="section-block">
          <div className="section-header">
            <div>
              <h2>Current hypothesis support</h2>
              <p>Illustrative likelihoods; model support is not probability of guilt.</p>
            </div>
            <HelpTip
              label="Explain information gain"
              text="Expected information gain estimates how much examining an eligible source may reduce model uncertainty."
            />
          </div>
          <ProbabilityBars result={inv} />
          <div style={{ marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--border-subtle)', display: 'grid', gap: 6 }}>
            <div className="muted" style={{ fontWeight: 600 }}>Source availability</div>
            {Object.entries(workspace.source_states || {}).map(([src, st]) => (
              <div key={src} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
                <span>{label(src)}</span>
                <StatusBadge value={sourceStatusLabel(st)} tone={sourceStatusTone(st)} />
              </div>
            ))}
          </div>
        </section>
      </div>

      <ScopeEditor key={id} caseData={cobj} />
      {cobj.scenario && <MentorGuide workspace={workspace} />}
    </div>
  );
}
