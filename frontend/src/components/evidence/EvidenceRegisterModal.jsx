import React, { useRef, useState } from 'react';
import { api } from '../../services/api.js';
import { useInvestigation } from '../../context/InvestigationContext.jsx';
import { Modal } from '../common/Modal.jsx';
import { HelpTip } from '../common/HelpTip.jsx';
import { downloadCsvTemplate } from '../../utils/format.js';

export function EvidenceRegisterModal({ presetSource = 'network', onClose }) {
  const { id, workspace, act, mutating, openInspector, openRecoverModal } = useInvestigation();
  const fileInput = useRef(null);
  const [form, setForm] = useState({
    source_type: presetSource || 'network',
    source_description: '',
    collector: workspace?.case?.case_metadata?.investigator || '',
    acquisition_method: '',
    acquired_at: new Date().toISOString(),
    authorized: false,
    synthetic: false,
    provenance_notes: '',
    confirm_source_available: false,
  });
  const [file, setFile] = useState(null);
  const [progress, setProgress] = useState(null);
  const [statusMsg, setStatusMsg] = useState('');
  const [recoveryCandidate, setRecoveryCandidate] = useState(null);

  const srcState = workspace?.source_states?.[form.source_type];
  const caseUnauthorized = srcState && !srcState.authorized;
  const caseUnavailable = srcState && !srcState.available;

  const submit = async (e) => {
    e.preventDefault();
    if (!file) {
      setStatusMsg('Select an evidence file first.');
      return;
    }
    setStatusMsg('');
    setRecoveryCandidate(null);
    setProgress(0);
    const payload = new FormData();
    Object.entries(form).forEach(([k, v]) => payload.append(k, String(v)));
    payload.append('file', file);
    const res = await act(
      () =>
        api.post(`/cases/${id}/evidence`, payload, {
          onUploadProgress: (ev) => {
            if (ev.total) setProgress(Math.round((100 * ev.loaded) / ev.total));
          },
        }),
      null
    );
    setProgress(null);
    if (!res) {
      setStatusMsg('Evidence registration rejected; review validation message above.');
      return;
    }
    if (res.data.recovery_available) {
      setRecoveryCandidate(res.data);
      setStatusMsg(res.data.message);
      return;
    }
    if (res.data.duplicate) {
      setStatusMsg(`Identical verified evidence already exists (${res.data.existing_evidence_id}).`);
      return;
    }
    openInspector('evidence', res.data);
    onClose();
  };

  const switchToRecovery = () => {
    const existing = workspace?.evidence?.find((x) => x.id === recoveryCandidate?.existing_evidence_id);
    if (existing) {
      onClose();
      openRecoverModal(existing);
    }
  };

  return (
    <Modal title="Register case evidence" onClose={onClose} maxWidth={680}>
      <form className="form-grid" onSubmit={submit}>
        {caseUnauthorized && (
          <div className="notice-bar danger">
            Saved case configuration marks this source unauthorized. Update authorization in Investigation Engine before acquiring.
          </div>
        )}
        {caseUnavailable && !caseUnauthorized && (
          <div className="notice-bar warning">
            Saved case configuration marks this source unavailable. Confirm availability below if new evidence was obtained.
          </div>
        )}

        <div className="form-grid two">
          <label className="field">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
              Evidence category
              <HelpTip
                label="Explain evidence categories"
                text="Authentication and network logs accept CSV; file activity accepts CSV or JSON arrays."
              />
            </span>
            <select
              className="select"
              value={form.source_type}
              onChange={(e) => setForm({ ...form, source_type: e.target.value })}
            >
              <option value="network">Network activity (CSV)</option>
              <option value="authentication">Authentication (CSV)</option>
              <option value="file_activity">File activity (CSV / JSON)</option>
            </select>
          </label>
          <label className="field">
            <span>Evidence source</span>
            <input
              required
              className="input"
              placeholder="e.g., Firewall export"
              value={form.source_description}
              onChange={(e) => setForm({ ...form, source_description: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Collector</span>
            <input
              required
              className="input"
              placeholder="Analyst or system owner"
              value={form.collector}
              onChange={(e) => setForm({ ...form, collector: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Acquisition method</span>
            <input
              required
              className="input"
              placeholder="e.g., Read-only CSV export"
              value={form.acquisition_method}
              onChange={(e) => setForm({ ...form, acquisition_method: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Acquisition timestamp (ISO 8601 with TZ)</span>
            <input
              required
              className="input mono"
              value={form.acquired_at}
              onChange={(e) => setForm({ ...form, acquired_at: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Provenance notes (optional)</span>
            <input
              className="input"
              placeholder="Scope or chain-of-custody notes"
              value={form.provenance_notes}
              onChange={(e) => setForm({ ...form, provenance_notes: e.target.value })}
            />
          </label>
        </div>

        <label
          className="field"
          style={{
            padding: 10,
            border: '1px dashed var(--border-strong)',
            borderRadius: 'var(--radius-sm)',
            background: 'var(--bg-canvas)',
          }}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            if (e.dataTransfer.files.length === 1) {
              fileInput.current.files = e.dataTransfer.files;
              setFile(e.dataTransfer.files[0]);
            } else {
              setStatusMsg('Drop one file at a time.');
            }
          }}
        >
          <span>Evidence file (CSV or JSON)</span>
          <input
            ref={fileInput}
            type="file"
            accept=".csv,.json"
            required
            onChange={(e) => setFile(e.target.files?.[0] || null)}
          />
          {file && (
            <span className="mono muted">
              Selected: {file.name} · {file.size} bytes
            </span>
          )}
        </label>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 14 }}>
          <label className="check-row">
            <input
              type="checkbox"
              required
              checked={form.authorized}
              onChange={(e) => setForm({ ...form, authorized: e.target.checked })}
            />
            Collection is authorized
          </label>
          <label className="check-row">
            <input
              type="checkbox"
              checked={form.synthetic}
              onChange={(e) => setForm({ ...form, synthetic: e.target.checked })}
            />
            Synthetic laboratory data
          </label>
          {caseUnavailable && !caseUnauthorized && (
            <label className="check-row">
              <input
                type="checkbox"
                checked={form.confirm_source_available}
                onChange={(e) => setForm({ ...form, confirm_source_available: e.target.checked })}
              />
              Confirm source is now available
            </label>
          )}
        </div>

        {progress !== null && (
          <div className="muted">
            Upload progress: {progress}%
          </div>
        )}
        {statusMsg && (
          <div className="notice-bar warning" role="status">
            <span>{statusMsg}</span>
            {recoveryCandidate && (
              <button type="button" className="btn btn-sm" onClick={switchToRecovery}>
                Recover invalid evidence
              </button>
            )}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginTop: 4 }}>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => downloadCsvTemplate(form.source_type)}
          >
            Download CSV template
          </button>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>
              Cancel
            </button>
            <button type="submit" className="btn" disabled={mutating || caseUnauthorized}>
              {mutating ? 'Registering…' : 'Register evidence'}
            </button>
          </div>
        </div>
      </form>
    </Modal>
  );
}
