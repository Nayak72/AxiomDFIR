import React, { useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API_BASE, api } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { HelpTip } from '../components/common/HelpTip.jsx';
import { formatUtc, label, leadingText } from '../utils/format.js';

export default function ResponseReport() {
  const {
    id,
    workspace,
    act,
    mutating,
    refresh,
    openEvidenceById,
    reportSnapshot,
    setReportSnapshot,
  } = useInvestigation();
  const [params] = useSearchParams();
  const [tab, setTab] = useState(() => params.get('tab') || 'response');

  const [respForm, setRespForm] = useState({
    severity: 'medium',
    ongoing_harm: false,
    volatile_evidence_available: false,
    notes: '',
  });
  const [respUnsaved, setRespUnsaved] = useState(false);

  const [reviewForm, setReviewForm] = useState({
    conclusion: 'inconclusive',
    notes: '',
    disagreement_justification: '',
    contradiction_acknowledgment: '',
    supporting_evidence_ids: [],
  });
  const [dispositions, setDispositions] = useState({});
  const [reviewUnsaved, setReviewUnsaved] = useState(false);
  const [reviewDraftRevision, setReviewDraftRevision] = useState(null);

  const [reportType, setReportType] = useState('detailed');
  const [previewZoom, setPreviewZoom] = useState('fit');
  const [previewBusy, setPreviewBusy] = useState(false);
  const [reportError, setReportError] = useState('');

  const lastCaseIdRef = useRef(null);
  const lastCaseSeverityRef = useRef(null);

  useEffect(() => {
    const requested = params.get('tab');
    if (requested && ['response', 'review', 'report'].includes(requested)) {
      setTab(requested);
    }
  }, [params]);

  // Restore saved case-specific forms on case switch; preserve unsaved edits on ordinary same-case refreshes
  useEffect(() => {
    if (!workspace) {
      lastCaseIdRef.current = null;
      lastCaseSeverityRef.current = null;
      setRespForm({ severity: 'medium', ongoing_harm: false, volatile_evidence_available: false, notes: '' });
      setRespUnsaved(false);
      setReviewForm({
        conclusion: 'inconclusive',
        notes: '',
        disagreement_justification: '',
        contradiction_acknowledgment: '',
        supporting_evidence_ids: [],
      });
      setDispositions({});
      setReviewUnsaved(false);
      setReviewDraftRevision(null);
      return;
    }

    const caseSeverity = workspace.case?.case_metadata?.severity || 'medium';
    const savedResp = workspace.response;
    const savedRev = workspace.review;
    const isCaseSwitch = lastCaseIdRef.current !== id;

    if (isCaseSwitch) {
      lastCaseIdRef.current = id;
      lastCaseSeverityRef.current = caseSeverity;
      // Authoritative severity always comes from case_metadata.severity after a case severity change
      setRespForm({
        severity: caseSeverity,
        ongoing_harm: Boolean(savedResp?.inputs?.ongoing_harm),
        volatile_evidence_available: Boolean(savedResp?.inputs?.volatile_evidence_available),
        notes: savedResp?.inputs?.notes || '',
      });
      setRespUnsaved(false);

      if (savedRev) {
        setReviewForm({
          conclusion: savedRev.conclusion || 'inconclusive',
          notes: savedRev.notes || '',
          disagreement_justification: savedRev.disagreement_justification || '',
          contradiction_acknowledgment: savedRev.contradiction_acknowledgment || '',
          supporting_evidence_ids: savedRev.supporting_evidence_ids || [],
        });
        const dispMap = {};
        for (const d of savedRev.contradiction_dispositions || []) {
          dispMap[d.observation_id] = {
            status: d.status,
            related_evidence_ids: d.related_evidence_ids || [],
            explanation: d.explanation || '',
            investigator_notes: d.investigator_notes || '',
          };
        }
        setDispositions(dispMap);
      } else {
        setReviewForm({
          conclusion: 'inconclusive',
          notes: '',
          disagreement_justification: '',
          contradiction_acknowledgment: '',
          supporting_evidence_ids: [],
        });
        setDispositions({});
      }
      setReviewUnsaved(false);
      setReviewDraftRevision(null);
    } else {
      // Same case refresh: update authoritative severity if backend severity changed, but keep unsaved text edits
      if (lastCaseSeverityRef.current !== caseSeverity) {
        lastCaseSeverityRef.current = caseSeverity;
        setRespForm((prev) => ({ ...prev, severity: caseSeverity }));
      } else if (!respUnsaved && savedResp?.inputs) {
        setRespForm({
          severity: caseSeverity,
          ongoing_harm: Boolean(savedResp.inputs.ongoing_harm),
          volatile_evidence_available: Boolean(savedResp.inputs.volatile_evidence_available),
          notes: savedResp.inputs.notes || '',
        });
      }
      if (!reviewUnsaved && savedRev) {
        setReviewForm({
          conclusion: savedRev.conclusion || 'inconclusive',
          notes: savedRev.notes || '',
          disagreement_justification: savedRev.disagreement_justification || '',
          contradiction_acknowledgment: savedRev.contradiction_acknowledgment || '',
          supporting_evidence_ids: savedRev.supporting_evidence_ids || [],
        });
      }
    }
  }, [id, workspace, respUnsaved, reviewUnsaved]);

  if (!id || !workspace) {
    return (
      <div className="section-block">
        <h2>Response &amp; Report</h2>
        <p className="muted" style={{ marginTop: 4 }}>
          Select a case to plan advisory response actions, review findings, and preview reports.
        </p>
      </div>
    );
  }

  const assessment = workspace.investigation;
  const savedResponse = workspace.response;
  const savedReview = workspace.review;
  const reviewHistory = workspace.case?.case_metadata?.review_history || [];
  const activeVerifiedEv = (workspace.evidence || []).filter(
    (e) => e.is_active && e.integrity_status === 'VERIFIED'
  );
  const contradictions = (assessment.matrix || []).filter((m) => m.contradiction);

  const respDiffersFromSaved = Boolean(
    savedResponse?.inputs &&
      (savedResponse.inputs.severity !== respForm.severity ||
        Boolean(savedResponse.inputs.ongoing_harm) !== Boolean(respForm.ongoing_harm) ||
        Boolean(savedResponse.inputs.volatile_evidence_available) !==
          Boolean(respForm.volatile_evidence_available) ||
        (savedResponse.inputs.notes || '') !== respForm.notes)
  );
  const responseOutdated = Boolean(savedResponse && (savedResponse.fresh === false || respDiffersFromSaved));

  const currentReviewFreshness =
    savedReview && savedReview.fresh !== false ? 'reviewed' : savedReview ? 'outdated' : 'unreviewed';
  const snapshotForThisCase = reportSnapshot && reportSnapshot.caseId === id ? reportSnapshot : null;
  const snapshotTypeMismatch = Boolean(snapshotForThisCase && snapshotForThisCase.reportType !== reportType);
  const snapshotStale = Boolean(
    snapshotForThisCase &&
      (snapshotForThisCase.assessmentRevision !== assessment.assessment_revision ||
        snapshotForThisCase.workspaceRevision !== workspace.workspace_revision ||
        snapshotForThisCase.reviewFreshness !== currentReviewFreshness)
  );
  const hasCurrentMatchingPreview = Boolean(snapshotForThisCase && !snapshotTypeMismatch && !snapshotStale);

  const loadPreview = async (typeToLoad = reportType) => {
    try {
      setPreviewBusy(true);
      setReportError('');
      const res = await api.get(`/cases/${id}/report`, {
        params: { report_type: typeToLoad, preview: true },
        responseType: 'blob',
      });
      if (!res.headers['content-type']?.includes('application/pdf')) {
        throw new Error('Unexpected report format');
      }
      const objectUrl = URL.createObjectURL(res.data);
      const snapId = res.headers['x-axiom-snapshot-id'];
      const integrityChanged = res.headers['x-axiom-integrity-changed'] === 'true';
      setReportSnapshot({
        snapshotId: snapId,
        caseId: id,
        reportType: typeToLoad,
        assessmentRevision: res.headers['x-axiom-assessment-revision'] || assessment.assessment_revision,
        workspaceRevision: res.headers['x-axiom-workspace-revision'] || workspace.workspace_revision,
        generatedAt: res.headers['x-axiom-generated-at'] || new Date().toISOString(),
        reviewFreshness: res.headers['x-axiom-review-freshness'] || currentReviewFreshness,
        objectUrl,
        integrityChanged,
      });
      if (integrityChanged) {
        refresh();
      }
    } catch {
      setReportError('Could not generate report preview. Check the backend connection and try again.');
    } finally {
      setPreviewBusy(false);
    }
  };

  const downloadReport = async (typeToDownload = reportType, requireSnapshot = false) => {
    try {
      setReportError('');
      const paramsObj = { report_type: typeToDownload };
      if (requireSnapshot) {
        if (!hasCurrentMatchingPreview) {
          setReportError('Preview is outdated or does not match selected type. Refresh preview first.');
          return;
        }
        paramsObj.snapshot_id = snapshotForThisCase.snapshotId;
      }

      const res = await api.get(`/cases/${id}/report`, {
        params: paramsObj,
        responseType: 'blob',
      });
      if (!res.headers['content-type']?.includes('application/pdf')) {
        throw new Error('Unexpected report format');
      }
      const dispHeader = res.headers['content-disposition'] || '';
      const match = dispHeader.match(/filename="([^"]+)"/);
      const filename = match ? match[1] : `AxiomDFIR_${workspace.case_ref}_${typeToDownload}.pdf`;
      const url = URL.createObjectURL(res.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      if (res.headers['x-axiom-integrity-changed'] === 'true') {
        refresh();
      }
    } catch (e) {
      if (e.response?.status === 409) {
        refresh();
        setReportError('Displayed preview snapshot became outdated; click Refresh preview before downloading.');
      } else {
        setReportError('Could not download the report. Check the backend connection and try again.');
      }
    }
  };

  const submitResponse = async (e) => {
    e.preventDefault();
    const res = await act(() => api.post(`/cases/${id}/response`, respForm), 'Response recommendations generated.');
    if (res) {
      setRespUnsaved(false);
    }
  };

  const activeAssessmentRevision = assessment.assessment_revision;
  const reviewDraftStale = Boolean(
    reviewUnsaved && reviewDraftRevision && reviewDraftRevision !== activeAssessmentRevision
  );
  const markReviewDirty = () => {
    setReviewUnsaved(true);
    setReviewDraftRevision((prev) => prev || activeAssessmentRevision);
  };
  const selectedModelSupport =
    reviewForm.conclusion !== 'inconclusive' ? assessment.posterior?.[reviewForm.conclusion] ?? 0 : null;
  const isManualDisagreementDraft = Boolean(
    reviewForm.conclusion !== 'inconclusive' &&
      (reviewForm.conclusion !== assessment.leading_hypothesis ||
        (selectedModelSupport !== null && selectedModelSupport < 0.8))
  );

  const submitReview = async (e) => {
    e.preventDefault();
    if (reviewDraftStale) {
      return;
    }
    const dispList = contradictions.map((m) => {
      const d = dispositions[m.observation_id] || {};
      return {
        observation_id: m.observation_id,
        status: d.status || 'detected',
        related_evidence_ids: d.related_evidence_ids || [],
        explanation: d.explanation || '',
        investigator_notes: d.investigator_notes || '',
      };
    });
    const res = await act(
      () =>
        api.post(`/cases/${id}/review`, {
          ...reviewForm,
          contradiction_dispositions: dispList,
          assessment_revision: reviewDraftRevision || activeAssessmentRevision,
        }),
      'Investigator review recorded.'
    );
    if (res) {
      setReviewUnsaved(false);
      setReviewDraftRevision(null);
    }
  };

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="page-header">
        <div>
          <h1>Response &amp; Report</h1>
          <p className="muted">Advisory incident response, structured contradiction review, and synchronized PDF reporting.</p>
        </div>
        <div className="page-header-actions">
          {workspace.case.scenario && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={mutating}
              onClick={() => {
                if (window.confirm('Reset this demo case and restore its original scenario manifest?')) {
                  act(() => api.post(`/demo/${id}/reset`), 'Demo scenario reset to manifest baseline.');
                }
              }}
            >
              Reset demo case
            </button>
          )}
        </div>
      </div>

      <div className="tabs-bar" role="tablist">
        {[
          ['response', 'Response Planning'],
          ['review', 'Findings Review'],
          ['report', 'Report Preview'],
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

      {tab === 'response' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Current incident conditions (advisory only)</h2>
                <p>Severity synchronizes with case metadata; recommendations never execute infrastructure changes.</p>
              </div>
              {respUnsaved && <StatusBadge value="Unsaved edits" tone="warning" />}
            </div>
            <form className="form-grid" onSubmit={submitResponse}>
              <label className="field">
                <span>Incident severity</span>
                <select
                  className="select"
                  value={respForm.severity}
                  onChange={(e) => {
                    setRespUnsaved(true);
                    setRespForm({ ...respForm, severity: e.target.value });
                  }}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={respForm.ongoing_harm}
                  onChange={(e) => {
                    setRespUnsaved(true);
                    setRespForm({ ...respForm, ongoing_harm: e.target.checked });
                  }}
                />
                Ongoing harmful activity (containment takes precedence)
              </label>
              <label className="check-row">
                <input
                  type="checkbox"
                  checked={respForm.volatile_evidence_available}
                  onChange={(e) => {
                    setRespUnsaved(true);
                    setRespForm({ ...respForm, volatile_evidence_available: e.target.checked });
                  }}
                />
                Volatile evidence available
              </label>
              <label className="field">
                <span>Investigator response notes</span>
                <textarea
                  className="textarea"
                  rows="3"
                  maxLength={4000}
                  value={respForm.notes}
                  onChange={(e) => {
                    setRespUnsaved(true);
                    setRespForm({ ...respForm, notes: e.target.value });
                  }}
                />
              </label>
              {responseOutdated && (
                <div className="notice-bar warning">
                  <div>
                    <strong>Saved plan is outdated.</strong>{' '}
                    {savedResponse?.inputs && (
                      <span>
                        Generated under: severity={savedResponse.inputs.severity}, ongoing_harm=
                        {String(savedResponse.inputs.ongoing_harm)}.
                      </span>
                    )}{' '}
                    Regenerate recommendations to match current conditions.
                  </div>
                </div>
              )}
              <div>
                <button type="submit" className="btn" disabled={mutating}>
                  {savedResponse ? 'Regenerate recommendations' : 'Generate recommendations'}
                </button>
              </div>
            </form>
          </section>

          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Advisory action checklist</h2>
                <p>Statuses document human review only.</p>
              </div>
              {savedResponse && (
                <StatusBadge
                  value={responseOutdated ? 'Outdated plan' : 'Current plan'}
                  tone={responseOutdated ? 'warning' : 'success'}
                />
              )}
            </div>
            {!savedResponse ? (
              <p className="muted">Generate recommendations from the conditions form to build a case-specific checklist.</p>
            ) : (
              <div style={{ display: 'grid', gap: 8 }}>
                <div className="notice-bar info">
                  <div>
                    <strong>Priority: {savedResponse.priority}</strong>
                    <div className="muted" style={{ fontSize: 11 }}>
                      Historical plan inputs: severity={savedResponse.inputs?.severity}, ongoing_harm=
                      {String(savedResponse.inputs?.ongoing_harm)} · Generated {formatUtc(savedResponse.generated_at)}
                    </div>
                  </div>
                  {savedResponse.stale_reason && <span>{savedResponse.stale_reason}</span>}
                </div>
                {savedResponse.warnings?.map((w, i) => (
                  <div key={i} className="notice-bar danger">{w}</div>
                ))}
                {(savedResponse.action_details || []).map((item, idx) => {
                  const entry = savedResponse.checklist?.[String(idx)] || { status: 'pending', notes: '' };
                  return (
                    <div key={idx} className="section-block" style={{ padding: 10, display: 'grid', gap: 6 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                        <strong>{item.category}</strong>
                        <span className="muted" style={{ fontSize: 11 }}>{item.related_finding}</span>
                      </div>
                      <p style={{ fontSize: 12 }}>{item.action}</p>
                      <div className="muted" style={{ fontSize: 11 }}>
                        <strong>Reason:</strong> {item.reason} · <strong>Evidence impact:</strong> {item.evidence_impact}
                      </div>
                      <div className="form-grid two">
                        <label className="field">
                          <span>Status</span>
                          <select
                            className="select"
                            value={entry.status}
                            disabled={mutating}
                            onChange={(e) =>
                              act(
                                () =>
                                  api.patch(`/cases/${id}/response`, {
                                    index: idx,
                                    status: e.target.value,
                                    notes: entry.notes,
                                  }),
                                'Checklist updated.'
                              )
                            }
                          >
                            <option value="pending">Pending</option>
                            <option value="reviewed">Reviewed</option>
                            <option value="recommended">Recommended</option>
                            <option value="recorded_completed">Recorded as completed</option>
                          </select>
                        </label>
                        <label className="field">
                          <span>Checklist note</span>
                          <input
                            className="input"
                            key={`${idx}-${entry.updated_at || ''}`}
                            defaultValue={entry.notes}
                            onBlur={(e) => {
                              if (e.target.value !== entry.notes) {
                                act(
                                  () =>
                                    api.patch(`/cases/${id}/response`, {
                                      index: idx,
                                      status: entry.status,
                                      notes: e.target.value,
                                    }),
                                  'Checklist note saved.'
                                );
                              }
                            }}
                          />
                        </label>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === 'review' && (
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <section className="section-block">
            <div className="section-header">
              <div>
                <h2>Investigator conclusion &amp; contradiction dispositions</h2>
                <p>
                  Model: {leadingText(assessment)} · {label(assessment.status)} · Rev{' '}
                  <span className="mono">{assessment.assessment_revision}</span>
                </p>
              </div>
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                {reviewDraftStale ? (
                  <StatusBadge value="Draft outdated" tone="warning" />
                ) : reviewUnsaved ? (
                  <StatusBadge value="Unsaved draft" tone="info" />
                ) : null}
                <HelpTip
                  label="Explain review conclusion"
                  text="Supported conclusions require sufficient reviewed evidence and documented resolution of any contradictions using contradiction-specific verified evidence."
                />
              </div>
            </div>

            {reviewDraftStale && (
              <div className="notice-bar warning" role="alert" style={{ marginBottom: 10 }}>
                <div>
                  <strong>Underlying findings changed while editing.</strong> Your unsaved notes were preserved, but this draft started at revision{' '}
                  <span className="mono">{reviewDraftRevision}</span> while current findings are revision{' '}
                  <span className="mono">{assessment.assessment_revision}</span>. Review the updated assessment before submitting.
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setReviewDraftRevision(assessment.assessment_revision)}
                >
                  Acknowledge updated findings
                </button>
              </div>
            )}

            <form className="form-grid" onSubmit={submitReview}>
              {contradictions.length > 0 && (
                <div style={{ display: 'grid', gap: 8 }}>
                  <div className="notice-bar warning">
                    Active contradictions detected. Resolving a contradiction for a supported conclusion requires citing the specific explanatory finding evidence (e.g., corroborated backup records for unexpected transfer).
                  </div>
                  {contradictions.map((m) => {
                    const current = dispositions[m.observation_id] || {
                      status: 'detected',
                      related_evidence_ids: [],
                      explanation: '',
                      investigator_notes: '',
                    };
                    const setField = (patch) => {
                      markReviewDirty();
                      setDispositions({ ...dispositions, [m.observation_id]: { ...current, ...patch } });
                    };
                    return (
                      <div key={m.observation_id} className="section-block" style={{ padding: 10, display: 'grid', gap: 8 }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <strong>Contradiction: {label(m.outcome)}</strong>
                          <span className="mono muted">{m.observation_id}</span>
                        </div>
                        <label className="field">
                          <span>Disposition status</span>
                          <select className="select" value={current.status} onChange={(e) => setField({ status: e.target.value })}>
                            <option value="detected">Detected</option>
                            <option value="under_review">Under review</option>
                            <option value="unresolved">Unresolved</option>
                            <option value="reviewed_unresolved">Reviewed but unresolved</option>
                            <option value="explained_with_supporting_evidence">Explained with supporting evidence</option>
                          </select>
                        </label>
                        <label className="field">
                          <span>Disposition explanation</span>
                          <textarea
                            className="textarea"
                            rows="2"
                            placeholder="Explain why this observation is corroborated or unresolved"
                            value={current.explanation}
                            onChange={(e) => setField({ explanation: e.target.value })}
                          />
                        </label>
                        <fieldset style={{ border: '1px solid var(--border-subtle)', borderRadius: 4, padding: 8 }}>
                          <legend className="muted" style={{ fontSize: 11 }}>Supporting evidence for disposition</legend>
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                            {activeVerifiedEv.map((ev) => (
                              <label key={ev.id} className="check-row" style={{ fontSize: 11 }}>
                                <input
                                  type="checkbox"
                                  checked={current.related_evidence_ids.includes(ev.id)}
                                  onChange={(e) =>
                                    setField({
                                      related_evidence_ids: e.target.checked
                                        ? [...current.related_evidence_ids, ev.id]
                                        : current.related_evidence_ids.filter((x) => x !== ev.id),
                                    })
                                  }
                                />
                                <span className="mono">{ev.display_id}</span> ({ev.original_filename})
                              </label>
                            ))}
                          </div>
                        </fieldset>
                      </div>
                    );
                  })}
                </div>
              )}

              <label className="field">
                <span>Investigator conclusion</span>
                <select
                  className="select"
                  value={reviewForm.conclusion}
                  onChange={(e) => {
                    markReviewDirty();
                    setReviewForm({ ...reviewForm, conclusion: e.target.value });
                  }}
                >
                  <option value="inconclusive">Inconclusive</option>
                  <option value="account_compromise">Account compromise</option>
                  <option value="insider_misuse">Insider misuse</option>
                  <option value="authorized_backup">Authorized backup</option>
                </select>
              </label>

              {isManualDisagreementDraft && (
                <div className="notice-bar warning">
                  <div>
                    <strong>Manual investigator interpretation (not model-supported):</strong> Selected hypothesis{' '}
                    {label(reviewForm.conclusion)} has {(selectedModelSupport * 100).toFixed(2)}% model support
                    (below the 80% threshold). Model posterior probabilities remain unchanged; provide a clear justification and verified finding evidence.
                  </div>
                </div>
              )}

              <label className="field">
                <span>Review notes</span>
                <textarea
                  required
                  className="textarea"
                  rows="3"
                  value={reviewForm.notes}
                  onChange={(e) => {
                    markReviewDirty();
                    setReviewForm({ ...reviewForm, notes: e.target.value });
                  }}
                />
              </label>

              <label className="field">
                <span>Model disagreement justification (if differing from leading explanation)</span>
                <textarea
                  className="textarea"
                  rows="2"
                  value={reviewForm.disagreement_justification}
                  onChange={(e) => {
                    markReviewDirty();
                    setReviewForm({ ...reviewForm, disagreement_justification: e.target.value });
                  }}
                />
              </label>

              <fieldset style={{ border: '1px solid var(--border-subtle)', borderRadius: 4, padding: 8 }}>
                <legend className="muted" style={{ fontSize: 11 }}>Supporting verified evidence</legend>
                <div style={{ display: 'grid', gap: 6 }}>
                  {activeVerifiedEv.map((ev) => (
                    <label key={ev.id} className="check-row">
                      <input
                        type="checkbox"
                        checked={reviewForm.supporting_evidence_ids.includes(ev.id)}
                        onChange={(e) => {
                          markReviewDirty();
                          setReviewForm({
                            ...reviewForm,
                            supporting_evidence_ids: e.target.checked
                              ? [...reviewForm.supporting_evidence_ids, ev.id]
                              : reviewForm.supporting_evidence_ids.filter((x) => x !== ev.id),
                          });
                        }}
                      />
                      <span className="mono">{ev.display_id}</span> {ev.original_filename}
                    </label>
                  ))}
                  {!activeVerifiedEv.length && <span className="muted">No active verified evidence available.</span>}
                </div>
              </fieldset>

              <div>
                <button type="submit" className="btn" disabled={mutating || reviewDraftStale}>
                  Record reviewed finding
                </button>
              </div>
            </form>
          </section>

          <section className="section-block" style={{ display: 'grid', gap: 10 }}>
            <div className="section-header">
              <h2>Saved review &amp; history</h2>
              {savedReview && (
                <StatusBadge
                  value={
                    savedReview.fresh === false
                      ? 'Outdated'
                      : savedReview.conclusion_basis === 'manual_investigator_interpretation'
                        ? 'Manual disagreement'
                        : 'Current'
                  }
                  tone={
                    savedReview.fresh === false ||
                    savedReview.conclusion_basis === 'manual_investigator_interpretation'
                      ? 'warning'
                      : 'success'
                  }
                />
              )}
            </div>
            {savedReview ? (
              <div className={`notice-bar ${savedReview.conclusion_basis === 'manual_investigator_interpretation' ? 'warning' : 'info'}`}>
                <div>
                  <strong>
                    {savedReview.fresh === false
                      ? 'Outdated review'
                      : savedReview.conclusion_basis === 'manual_investigator_interpretation'
                        ? 'Manual investigator interpretation (not model-supported)'
                        : savedReview.conclusion_basis === 'model_supported'
                          ? 'Model-supported review'
                          : 'Reviewed'}
                    : {label(savedReview.conclusion)}
                  </strong>
                  <div className="muted" style={{ marginTop: 2 }}>
                    {savedReview.notes}
                    {savedReview.stale_reason ? ` · ${savedReview.stale_reason}` : ''}
                  </div>
                  {savedReview.interpretation_limitations && (
                    <div className="muted" style={{ marginTop: 4, fontSize: 11 }}>
                      {savedReview.interpretation_limitations}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <p className="muted">No investigator review recorded yet.</p>
            )}

            {savedReview?.contradiction_dispositions?.length > 0 && (
              <div>
                <div className="muted" style={{ marginBottom: 4 }}>Recorded contradiction dispositions</div>
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Observation</th>
                        <th>Status</th>
                        <th>Evidence</th>
                        <th>Fresh</th>
                      </tr>
                    </thead>
                    <tbody>
                      {savedReview.contradiction_dispositions.map((d, i) => (
                        <tr key={i}>
                          <td className="mono">{d.observation_id}</td>
                          <td>{label(d.status)}</td>
                          <td>
                            {d.related_evidence_ids?.map((eid) => (
                              <button key={eid} type="button" className="table-link mono" style={{ marginRight: 6 }} onClick={() => openEvidenceById(eid)}>
                                {workspace.evidence.find((x) => x.id === eid)?.display_id || eid.slice(0, 8)}
                              </button>
                            ))}
                          </td>
                          <td>{d.fresh === false ? 'Outdated' : 'Current'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {reviewHistory.length > 0 && (
              <details>
                <summary style={{ cursor: 'pointer', fontSize: 12, fontWeight: 600 }}>
                  Prior reviews ({reviewHistory.length})
                </summary>
                <div style={{ display: 'grid', gap: 6, marginTop: 8 }}>
                  {reviewHistory.map((h, i) => (
                    <div key={i} className="section-block" style={{ padding: 8, fontSize: 12 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                        <strong>{label(h.conclusion)}</strong>
                        <span className="mono muted">{formatUtc(h.timestamp)}</span>
                      </div>
                      <p className="muted">{h.notes}</p>
                    </div>
                  ))}
                </div>
              </details>
            )}
          </section>
        </div>
      )}

      {tab === 'report' && (
        <div style={{ display: 'grid', gap: 10 }}>
          <div className="filter-toolbar">
            <label className="check-row" style={{ fontSize: 12 }}>
              Report type
              <select className="select" value={reportType} onChange={(e) => setReportType(e.target.value)}>
                <option value="detailed">Detailed forensic report</option>
                <option value="summary">Investigation summary report</option>
              </select>
            </label>

            <label className="check-row" style={{ fontSize: 12 }}>
              Zoom
              <select className="select" value={previewZoom} onChange={(e) => setPreviewZoom(e.target.value)}>
                <option value="fit">Fit width</option>
                <option value="85">85%</option>
                <option value="100">100%</option>
              </select>
            </label>

            <button type="button" className="btn btn-secondary" disabled={previewBusy} onClick={() => loadPreview(reportType)}>
              {previewBusy ? 'Generating…' : snapshotForThisCase ? 'Refresh preview' : 'Preview report'}
            </button>

            <button
              type="button"
              className="btn"
              disabled={Boolean(snapshotForThisCase && !hasCurrentMatchingPreview)}
              onClick={() => downloadReport(reportType, hasCurrentMatchingPreview)}
            >
              {hasCurrentMatchingPreview ? `Download previewed ${reportType} PDF` : `Generate & download ${reportType} PDF`}
            </button>

            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => downloadReport(reportType === 'detailed' ? 'summary' : 'detailed', false)}
            >
              Generate &amp; download {reportType === 'detailed' ? 'summary' : 'detailed'} PDF
            </button>
          </div>

          {reportError && (
            <div className="notice-bar danger" role="alert">
              {reportError}
            </div>
          )}

          {snapshotForThisCase && (snapshotStale || snapshotTypeMismatch) && (
            <div className="notice-bar warning">
              {snapshotTypeMismatch
                ? `Displayed preview is ${snapshotForThisCase.reportType}, while ${reportType} is selected. Click Refresh preview to load a matching ${reportType} snapshot.`
                : 'Displayed preview snapshot is outdated because case evidence, scope, review, or response state changed. Click Refresh preview before downloading it as current.'}
            </div>
          )}

          {snapshotForThisCase ? (
            <div style={{ display: 'grid', gap: 8 }}>
              <div className="notice-bar info" style={{ fontSize: 11 }}>
                <span>
                  Snapshot <span className="mono">{snapshotForThisCase.snapshotId?.slice(0, 8)}</span> ·{' '}
                  <strong>{snapshotForThisCase.reportType}</strong> · Rev{' '}
                  <span className="mono">{snapshotForThisCase.assessmentRevision}</span> · Status:{' '}
                  <strong>{snapshotForThisCase.reviewFreshness}</strong> · Generated{' '}
                  <span className="mono">{formatUtc(snapshotForThisCase.generatedAt)}</span>
                </span>
                <a
                  href={`${API_BASE}/cases/${id}/report?report_type=${snapshotForThisCase.reportType}&preview=true&snapshot_id=${snapshotForThisCase.snapshotId}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  Open PDF in new tab
                </a>
              </div>
              <div className="pdf-stage">
                <iframe
                  className="pdf-a4-frame"
                  style={{
                    maxWidth: previewZoom === '85' ? 680 : previewZoom === '100' ? 820 : '100%',
                  }}
                  title="Detailed forensic report preview"
                  src={snapshotForThisCase.objectUrl}
                />
              </div>
            </div>
          ) : (
            <div className="section-block" style={{ textAlign: 'center', padding: 28 }}>
              <p className="muted">
                Click <strong>Preview report</strong> to render an A4 PDF snapshot synchronized with revision{' '}
                <span className="mono">{assessment.assessment_revision}</span>.
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
