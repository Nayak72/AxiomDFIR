import React, { useState } from 'react';
import { api } from '../../services/api.js';
import { useInvestigation } from '../../context/InvestigationContext.jsx';
import { Modal } from '../common/Modal.jsx';

export function CreateCaseModal({ onClose }) {
  const { setId, act, mutating } = useInvestigation();
  const [name, setName] = useState('');
  const [investigator, setInvestigator] = useState('');
  const [severity, setSeverity] = useState('medium');
  const [description, setDescription] = useState('');
  const [scope, setScope] = useState({ target_hostname: '', account: '', destination_ip: '' });

  const submit = async (e) => {
    e.preventDefault();
    const res = await act(
      () => api.post('/cases', { name, investigator, severity, description, scope }),
      'Case created.'
    );
    if (res?.data?.id) {
      setId(res.data.id);
      onClose();
    }
  };

  return (
    <Modal title="Create investigation case" onClose={onClose} maxWidth={560}>
      <form className="form-grid" onSubmit={submit}>
        <label className="field">
          <span>Case title</span>
          <input
            required
            className="input"
            placeholder="e.g., Workstation PC01 outbound transfer"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <div className="form-grid two">
          <label className="field">
            <span>Investigator</span>
            <input
              className="input"
              placeholder="Analyst name"
              value={investigator}
              onChange={(e) => setInvestigator(e.target.value)}
            />
          </label>
          <label className="field">
            <span>Initial severity</span>
            <select className="select" value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
            </select>
          </label>
        </div>
        <label className="field">
          <span>Incident description</span>
          <textarea
            className="textarea"
            rows="2"
            placeholder="Summary of the reported alert or inquiry"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        <div className="form-grid two">
          <label className="field">
            <span>Target hostname (optional)</span>
            <input
              className="input mono"
              placeholder="PC01"
              value={scope.target_hostname}
              onChange={(e) => setScope({ ...scope, target_hostname: e.target.value })}
            />
          </label>
          <label className="field">
            <span>Target account (optional)</span>
            <input
              className="input mono"
              placeholder="employee01"
              value={scope.account}
              onChange={(e) => setScope({ ...scope, account: e.target.value })}
            />
          </label>
        </div>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 4 }}>
          <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
          <button type="submit" className="btn" disabled={mutating || !name.trim()}>
            {mutating ? 'Creating…' : 'Create case'}
          </button>
        </div>
      </form>
    </Modal>
  );
}
