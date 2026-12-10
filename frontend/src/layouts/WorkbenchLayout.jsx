import React, { useEffect, useRef, useState } from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  Archive,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  FileCheck,
  FlaskConical,
  LayoutDashboard,
  Network,
  Plus,
  ShieldCheck,
  Wrench,
} from 'lucide-react';
import { api } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { ErrorBoundary } from '../components/common/ErrorBoundary.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { InspectorDrawer } from '../components/common/InspectorDrawer.jsx';
import { CommandPalette } from '../components/common/CommandPalette.jsx';
import { Modal } from '../components/common/Modal.jsx';
import { CreateCaseModal } from '../components/evidence/CreateCaseModal.jsx';
import { EvidenceRegisterModal } from '../components/evidence/EvidenceRegisterModal.jsx';
import { RecoverEvidenceModal } from '../components/evidence/RecoverEvidenceModal.jsx';
import { TamperLabPanel } from '../components/evidence/TamperLabPanel.jsx';
import { label, sourceStatusLabel, sourceStatusTone } from '../utils/format.js';

const NAV_ITEMS = [
  ['/', LayoutDashboard, 'Case Overview'],
  ['/evidence', Archive, 'Evidence Vault'],
  ['/timeline', Network, 'Incident Explorer'],
  ['/investigation', BrainCircuit, 'Investigation Engine'],
  ['/response', FileCheck, 'Response & Report'],
  ['/research', FlaskConical, 'Research Lab'],
];

export function WorkbenchLayout({ children }) {
  const navigate = useNavigate();
  const {
    cases,
    id,
    setId,
    workspace,
    error,
    setError,
    loading,
    mutating,
    refresh,
    act,
    connection,
    toast,
    setToast,
    modal,
    openCreateCase,
    openRegisterModal,
    openLabTools,
    closeModal,
  } = useInvestigation();

  const [collapsed, setCollapsed] = useState(false);
  const [palette, setPalette] = useState(false);
  const paletteOrigin = useRef(null);

  useEffect(() => {
    const onKey = (e) => {
      const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName) || e.target.isContentEditable;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k' && !typing) {
        e.preventDefault();
        paletteOrigin.current = document.activeElement;
        setPalette(true);
      } else if (e.key === 'Escape') {
        setPalette(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const inv = workspace?.investigation;
  const relevantCount = (inv?.directly_relevant_count || 0) + (inv?.contextually_relevant_count || 0);

  return (
    <div className="workbench-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <header className="top-toolbar">
        <div className="toolbar-left">
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
          </button>
          <NavLink to="/" className="brand-lockup" style={{ textDecoration: 'none' }}>
            <ShieldCheck size={17} color="#77CDBB" />
            <strong>
              AXIOM<span>DFIR</span>
            </strong>
          </NavLink>
          <span className="toolbar-divider" aria-hidden="true" />
          <div className="case-breadcrumb">
            {workspace ? (
              <>
                <span className="mono">{workspace.case_ref}</span>
                <span>·</span>
                <strong style={{ color: 'var(--text-primary)' }}>{workspace.case.name}</strong>
              </>
            ) : (
              <span>No active case selected</span>
            )}
          </div>
        </div>

        <div className="toolbar-right">
          <select
            className="select case-select"
            aria-label="Active case"
            value={id}
            onChange={(e) => setId(e.target.value)}
          >
            <option value="">Select a case…</option>
            {cases.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>

          {inv && <StatusBadge value={inv.status} />}

          <span className="conn-pill" role="status">
            <i className={`conn-dot ${connection}`} aria-hidden="true" />
            Backend {connection}
            {connection === 'unavailable' && (
              <button
                type="button"
                className="table-link"
                style={{ fontSize: 11, marginLeft: 4 }}
                onClick={refresh}
              >
                Retry
              </button>
            )}
          </span>

          {workspace ? (
            <button
              type="button"
              className="btn btn-sm"
              disabled={mutating}
              onClick={() => act(() => api.post(`/cases/${id}/verify`), 'Case integrity verified.')}
            >
              Verify integrity
            </button>
          ) : (
            <button type="button" className="btn btn-sm" onClick={openCreateCase}>
              <Plus size={14} /> New case
            </button>
          )}
        </div>
      </header>

      <div className="workbench-body">
        <aside className={`left-sidebar ${collapsed ? 'collapsed' : ''}`} aria-label="Workspace navigation">
          <nav className="sidebar-nav">
            {NAV_ITEMS.map(([to, Icon, name]) => (
              <NavLink end={to === '/'} key={to} to={to} title={name}>
                <Icon size={15} aria-hidden="true" />
                <span className="nav-label">{name}</span>
              </NavLink>
            ))}
          </nav>

          {workspace?.source_states && (
            <div className="sidebar-section">
              <div className="sidebar-section-title">Case sources</div>
              {Object.entries(workspace.source_states).map(([src, st]) => (
                <div className="source-nav-item" key={src}>
                  <span>{label(src)}</span>
                  <StatusBadge value={sourceStatusLabel(st)} tone={sourceStatusTone(st)} />
                </div>
              ))}
            </div>
          )}

          <div className="sidebar-section sidebar-footer">
            <div className="sidebar-section-title">Laboratory tools</div>
            <button type="button" className="btn btn-secondary btn-sm" style={{ justifyContent: 'flex-start' }} onClick={openLabTools}>
              <Wrench size={13} /> Tampering &amp; Hash Lab
            </button>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ justifyContent: 'flex-start' }}
              onClick={() => {
                paletteOrigin.current = document.activeElement;
                setPalette(true);
              }}
            >
              Commands (Ctrl+K)
            </button>
            {workspace && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ justifyContent: 'flex-start' }}
                onClick={() => openRegisterModal('network')}
              >
                <Plus size={13} /> Register evidence
              </button>
            )}
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              style={{ justifyContent: 'flex-start' }}
              onClick={openCreateCase}
            >
              <Plus size={13} /> New case
            </button>
          </div>
        </aside>

        <div className="workspace-main-wrap">
          {error && (
            <div className="notice-bar danger" style={{ margin: '10px 18px 0' }} role="alert">
              <span>{error}</span>
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <button type="button" className="btn btn-secondary btn-sm" onClick={refresh}>
                  Retry
                </button>
                <button type="button" className="btn btn-ghost btn-sm" aria-label="Dismiss error" onClick={() => setError('')}>
                  ×
                </button>
              </div>
            </div>
          )}

          <div className="workspace-split">
            <main className="workspace-content" id="main-content" tabIndex="-1" aria-busy={loading}>
              {loading && workspace && (
                <div className="notice-bar info" role="status">
                  Synchronizing workspace state…
                </div>
              )}
              <ErrorBoundary>
                {loading && !workspace ? (
                  <div className="loading-skeleton" role="status" aria-label="Synchronizing investigation">
                    <span>Synchronizing investigation…</span>
                    <div aria-hidden="true">
                      <i />
                      <i />
                      <i />
                    </div>
                  </div>
                ) : (
                  children
                )}
              </ErrorBoundary>
            </main>

            <InspectorDrawer />
          </div>

          <footer className="status-bar">
            <div className="status-bar-group">
              <span className="mono">{workspace ? workspace.case_ref : 'NO-CASE'}</span>
              <span>Relevant events: {workspace ? relevantCount : 0}</span>
              <span>UTC</span>
            </div>
            <div className="status-bar-group">
              <span>Backend: {connection}</span>
              <span className="mono">Model v1.0.0</span>
            </div>
          </footer>
        </div>
      </div>

      {toast && (
        <div className="toast-banner" role="status">
          <span>{toast}</span>
          <button type="button" className="btn btn-ghost btn-sm" aria-label="Dismiss notification" onClick={() => setToast('')}>
            ×
          </button>
        </div>
      )}

      {palette && <CommandPalette onClose={() => setPalette(false)} origin={paletteOrigin} />}
      {modal?.type === 'create_case' && <CreateCaseModal onClose={closeModal} />}
      {modal?.type === 'register_evidence' && (
        <EvidenceRegisterModal presetSource={modal.payload?.sourceType} onClose={closeModal} />
      )}
      {modal?.type === 'recover_evidence' && (
        <RecoverEvidenceModal item={modal.payload} onClose={closeModal} />
      )}
      {modal?.type === 'lab_tools' && (
        <Modal title="Laboratory tampering & hash verification tools" onClose={closeModal} maxWidth={640}>
          <TamperLabPanel />
        </Modal>
      )}
    </div>
  );
}
