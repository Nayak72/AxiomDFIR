import React, { useState } from 'react';
import { api } from '../../services/api.js';
import { useInvestigation } from '../../context/InvestigationContext.jsx';
import { Modal } from '../common/Modal.jsx';

export function RecoverEvidenceModal({ item, onClose }) {
  const { workspace, act, mutating, openInspector } = useInvestigation();
  const [collector, setCollector] = useState(
    workspace?.case?.case_metadata?.investigator || item?.metadata?.collector || ''
  );
  const [recoveryMethod, setRecoveryMethod] = useState('Trusted vault re-acquisition');
  const [acquiredAt, setAcquiredAt] = useState(new Date().toISOString());
  const [provenanceNotes, setProvenanceNotes] = useState(
    'Re-acquired matching original registered SHA-256.'
  );
  const [confirmAvailable, setConfirmAvailable] = useState(false);
  const [file, setFile] = useState(null);

  if (!item) return null;

  const srcState = workspace?.source_states?.[item.source_type];
  const unauthorized = srcState && !srcState.authorized;
  const unavailable = srcState && !srcState.available;

  const submit = async (e) => {
    e.preventDefault();
    if (!file || unauthorized || (unavailable && !confirmAvailable)) return;
    const payload = new FormData();
    payload.append('collector', collector);
    payload.append('recovery_method', recoveryMethod);
    payload.append('acquired_at', acquiredAt);
    payload.append('provenance_notes', provenanceNotes);
    payload.append('source_description', item.metadata?.source_description || '');
    payload.append('confirm_source_available', String(confirmAvailable));
    payload.append('file', file);
    const res = await act(
      () => api.post(`/evidence/${item.id}/recover`, payload),
      'Evidence recovered and linked to historical record.'
    );
    if (res?.data?.evidence) {
      openInspector('evidence', res.data.evidence);
      onClose();
    }
  };

  return (
    <Modal title={`Recover evidence (${item.display_id || item.original_filename})`} onClose={onClose} maxWidth={600}>
      <form className="form-grid" onSubmit={submit}>
        {unauthorized && (
          <div className="notice-bar danger">
            Saved case configuration marks this source unauthorized. Update authorization in Investigation Engine before recovering.
          </div>
        )}
        {unavailable && !unauthorized && (
          <div className="notice-bar warning">
            This source is currently marked unavailable. Confirm below that replacement evidence has been obtained and is now available.
          </div>
        )}
        <div className="notice-bar warning">
          Replacing an invalid or missing copy preserves the original integrity failure ({item.integrity_status}) and custody log. The replacement must match the reference SHA-256 exactly.
        </div>
        <div>
          <div className="muted" style={{ marginBottom: 4 }}>Required reference SHA-256</div>
          <div className="hash-box">{item.sha256}</div>
        </div>
        <div className="form-grid two">
          <label className="field">
            <span>Investigator / collector</span>
            <input required className="input" value={collector} onChange={(e) => setCollector(e.target.value)} />
          </label>
          <label className="field">
            <span>Recovery method</span>
            <input required className="input" value={recoveryMethod} onChange={(e) => setRecoveryMethod(e.target.value)} />
          </label>
        </div>
        <label className="field">
          <span>Recovery timestamp (UTC / TZ)</span>
          <input required className="input mono" value={acquiredAt} onChange={(e) => setAcquiredAt(e.target.value)} />
        </label>
        <label className="field">
          <span>Provenance / recovery notes</span>
          <input className="input" value={provenanceNotes} onChange={(e) => setProvenanceNotes(e.target.value)} />
        </label>
        <label className="field">
          <span>Trusted replacement file</span>
          <input type="file" accept=".csv,.json" required onChange={(e) => setFile(e.target.files?.[0] || null)} />
        </label>
        {unavailable && !unauthorized && (
          <label className="check-row">
            <input
              type="checkbox"
              required
              checked={confirmAvailable}
              onChange={(e) => setConfirmAvailable(e.target.checked)}
            />
            Confirm replacement evidence is now available for this source
          </label>
        )}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn" disabled={mutating || !file || unauthorized || (unavailable && !confirmAvailable)}>
            {mutating ? 'Recovering…' : 'Verify and recover copy'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
