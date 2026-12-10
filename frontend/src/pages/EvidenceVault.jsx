import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Plus, RefreshCw } from 'lucide-react';
import { api } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { TamperLabPanel } from '../components/evidence/TamperLabPanel.jsx';
import { formatBytes, formatUtc, label } from '../utils/format.js';

export default function EvidenceVault() {
  const {
    id,
    workspace,
    act,
    mutating,
    inspector,
    openInspector,
    openRegisterModal,
    openRecoverModal,
  } = useInvestigation();
  const [params] = useSearchParams();
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('all');
  const [integrity, setIntegrity] = useState('all');
  const [lifecycle, setLifecycle] = useState('all');
  const [sort, setSort] = useState('uploaded_at');
  const [page, setPage] = useState(0);

  useEffect(() => {
    setQuery('');
    setCategory('all');
    setIntegrity('all');
    setLifecycle('all');
    setPage(0);
  }, [id]);

  useEffect(() => {
    const ref = params.get('item');
    if (ref && workspace?.evidence?.length) {
      const match = workspace.evidence.find((e) => e.id === ref);
      if (match) openInspector('evidence', match);
    }
  }, [params, workspace?.evidence, openInspector]);

  if (!id || !workspace) {
    return (
      <div className="section-block">
        <h2>Evidence Vault</h2>
        <p className="muted" style={{ marginTop: 4 }}>Select or create a case to inspect and manage evidence artifacts.</p>
      </div>
    );
  }

  const evidence = workspace.evidence || [];
  const filtered = evidence
    .filter((e) => {
      if (category !== 'all' && e.source_type !== category) return false;
      if (integrity !== 'all' && e.integrity_status !== integrity) return false;
      if (lifecycle === 'active' && !e.is_active) return false;
      if (lifecycle === 'superseded' && e.is_active) return false;
      const hay = `${e.display_id || ''} ${e.id} ${e.original_filename} ${e.source_type} ${e.metadata?.source_description || ''} ${e.metadata?.collector || ''}`.toLowerCase();
      return hay.includes(query.toLowerCase());
    })
    .sort((a, b) => String(a[sort] || '').localeCompare(String(b[sort] || '')));

  const pageSize = 12;
  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, pages - 1);
  const pageRows = filtered.slice(currentPage * pageSize, (currentPage + 1) * pageSize);
  const selectedId = inspector?.type === 'evidence' ? inspector.data?.id : null;

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="page-header">
        <div>
          <h1>Evidence Vault</h1>
          <p className="muted">
            {evidence.filter((e) => e.is_active).length} active artifacts · {evidence.filter((e) => !e.is_active).length} historical superseded copies
          </p>
        </div>
        <div className="page-header-actions">
          <button
            type="button"
            className="btn btn-secondary"
            disabled={mutating}
            onClick={() => act(() => api.post(`/cases/${id}/verify`), 'All active evidence verified.')}
          >
            <RefreshCw size={14} /> Verify all
          </button>
          <button type="button" className="btn" onClick={() => openRegisterModal('network')}>
            <Plus size={14} /> Register evidence
          </button>
        </div>
      </div>

      <div className="filter-toolbar">
        <input
          className="input grow"
          aria-label="Search evidence"
          placeholder="Search EVD ref, filename, source, collector…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setPage(0);
          }}
        />
        <select
          className="select"
          aria-label="Filter evidence category"
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All categories</option>
          <option value="network">Network</option>
          <option value="authentication">Authentication</option>
          <option value="file_activity">File activity</option>
        </select>
        <select
          className="select"
          aria-label="Filter integrity"
          value={integrity}
          onChange={(e) => {
            setIntegrity(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All integrity states</option>
          <option value="VERIFIED">VERIFIED</option>
          <option value="HASH_MISMATCH">HASH_MISMATCH</option>
          <option value="MISSING">MISSING</option>
          <option value="READ_ERROR">READ_ERROR</option>
        </select>
        <select
          className="select"
          aria-label="Filter lifecycle"
          value={lifecycle}
          onChange={(e) => {
            setLifecycle(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All lifecycle states</option>
          <option value="active">Active only</option>
          <option value="superseded">Superseded only</option>
        </select>
        <select className="select" aria-label="Sort evidence" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="uploaded_at">Sort: Upload order</option>
          <option value="original_filename">Sort: Filename</option>
          <option value="source_type">Sort: Category</option>
        </select>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => {
            setQuery('');
            setCategory('all');
            setIntegrity('all');
            setLifecycle('all');
            setPage(0);
          }}
        >
          Clear
        </button>
      </div>

      <div className="table-wrap" style={{ maxHeight: 520 }}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Ref</th>
              <th>File</th>
              <th>Category</th>
              <th>Source / Collector</th>
              <th>Acquired</th>
              <th>Size</th>
              <th>Events</th>
              <th>Integrity</th>
              <th>Lifecycle</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {pageRows.map((e) => (
              <tr key={e.id} className={selectedId === e.id ? 'selected-row' : ''}>
                <td className="mono">{e.display_id || e.id.slice(0, 8)}</td>
                <td>
                  <button type="button" className="table-link" onClick={() => openInspector('evidence', e)}>
                    {e.original_filename}
                  </button>
                  {e.replaces_evidence_id && (
                    <div className="muted" style={{ fontSize: 10 }}>
                      Recovered copy
                    </div>
                  )}
                </td>
                <td>{label(e.source_type)}</td>
                <td>
                  <div>{e.metadata?.source_description || '—'}</div>
                  <div className="muted">{e.metadata?.collector || '—'}</div>
                </td>
                <td className="mono">{formatUtc(e.metadata?.acquired_at || e.uploaded_at)}</td>
                <td className="mono">{formatBytes(e.file_size)}</td>
                <td className="mono">{e.event_count ?? '—'}</td>
                <td>
                  <StatusBadge value={e.integrity_status} />
                </td>
                <td>
                  <StatusBadge
                    value={e.is_active ? 'Active' : 'Superseded'}
                    tone={e.is_active ? 'info' : 'warning'}
                  />
                </td>
                <td>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button type="button" className="btn btn-secondary btn-sm" onClick={() => openInspector('evidence', e)}>
                      Inspect
                    </button>
                    {e.is_active && e.integrity_status !== 'VERIFIED' && (
                      <button type="button" className="btn btn-sm" onClick={() => openRecoverModal(e)}>
                        Recover
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
            {!pageRows.length && (
              <tr>
                <td colSpan={10} className="muted" style={{ textAlign: 'center', padding: 20 }}>
                  No matching evidence artifacts.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
        <span className="muted">
          Showing {pageRows.length} of {filtered.length} matching items
        </span>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <button type="button" className="btn btn-secondary btn-sm" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>
            Previous
          </button>
          <span className="muted">
            Page {currentPage + 1} of {pages}
          </span>
          <button type="button" className="btn btn-secondary btn-sm" disabled={currentPage >= pages - 1} onClick={() => setPage(currentPage + 1)}>
            Next
          </button>
        </div>
      </div>

      <details className="section-block">
        <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>
          Laboratory tools — Evidence modification &amp; hash demonstration
        </summary>
        <div style={{ marginTop: 10 }}>
          <TamperLabPanel />
        </div>
      </details>
    </div>
  );
}
