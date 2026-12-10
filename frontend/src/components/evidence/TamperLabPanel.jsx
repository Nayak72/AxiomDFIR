import React, { useState } from 'react';
import { api } from '../../services/api.js';
import { useInvestigation } from '../../context/InvestigationContext.jsx';

export function TamperLabPanel() {
  const { setId } = useInvestigation();
  const [invalidation, setInvalidation] = useState(null);
  const [fileA, setFileA] = useState(null);
  const [fileB, setFileB] = useState(null);
  const [cmpResult, setCmpResult] = useState(null);
  const [err, setErr] = useState('');

  const runDemo = async () => {
    try {
      setErr('');
      const r = await api.post('/demo/tamper-demo');
      setCmpResult(r.data);
    } catch (e) {
      setErr(e.message);
    }
  };

  const runInvalidation = async () => {
    if (!window.confirm('Create and alter a new disposable synthetic case to demonstrate integrity failure?')) return;
    try {
      setErr('');
      const r = await api.post('/demo/invalidation-demo');
      setInvalidation(r.data);
    } catch (e) {
      setErr(e.response?.data?.detail?.message || e.message);
    }
  };

  const compareFiles = async (e) => {
    e.preventDefault();
    if (!fileA || !fileB) return;
    try {
      setErr('');
      const fd = new FormData();
      fd.append('original', fileA);
      fd.append('modified', fileB);
      const r = await api.post('/demo/tamper-check', fd);
      setCmpResult(r.data);
    } catch (e) {
      setErr(e.response?.data?.detail?.message || e.message);
    }
  };

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <p className="muted">
        Laboratory integrity demonstrations compare synthetic hashes or modify a newly created disposable case without altering active case files or fixtures.
      </p>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button type="button" className="btn btn-secondary" onClick={runDemo}>
          Run in-memory hash demonstration
        </button>
        <button type="button" className="btn btn-secondary" onClick={runInvalidation}>
          Demonstrate stored evidence failure
        </button>
      </div>

      {invalidation && (
        <div className="notice-bar warning">
          <div style={{ display: 'grid', gap: 4 }}>
            <strong>{invalidation.integrity_status}</strong>
            <span>{invalidation.message}</span>
            <span className="muted">
              Observations after failure: {Object.keys(invalidation.after?.observations || {}).length} · Invalid timeline records:{' '}
              {(invalidation.timeline || []).filter((x) => !x.valid).length}
            </span>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => setId(invalidation.case_id)}>
            Open disposable case
          </button>
        </div>
      )}

      <form className="form-grid two" onSubmit={compareFiles} style={{ alignItems: 'end' }}>
        <label className="field">
          <span>Original file</span>
          <input type="file" required onChange={(e) => setFileA(e.target.files?.[0] || null)} />
        </label>
        <label className="field">
          <span>Comparison file</span>
          <input type="file" required onChange={(e) => setFileB(e.target.files?.[0] || null)} />
        </label>
        <div>
          <button type="submit" className="btn btn-secondary">Compare SHA-256 hashes</button>
        </div>
      </form>

      {err && <div className="notice-bar danger">{err}</div>}

      {cmpResult && (
        <div className="hash-box">
          <div>Original: {cmpResult.original_sha256}</div>
          <div>Modified: {cmpResult.modified_sha256}</div>
          <div style={{ marginTop: 4, fontWeight: 700, color: cmpResult.match ? 'var(--status-success)' : 'var(--status-danger)' }}>
            {cmpResult.match ? 'HASHES MATCH' : 'HASH MISMATCH'}
          </div>
        </div>
      )}
    </div>
  );
}
