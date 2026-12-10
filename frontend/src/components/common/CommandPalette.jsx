import React, { useEffect, useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';

const COMMANDS = [
  ['Case Overview — Create, switch or review briefing', '/'],
  ['Evidence Vault — Register, inspect or recover evidence', '/evidence'],
  ['Incident Explorer — Timeline, entity graph and replay', '/timeline'],
  ['Investigation Engine — Hypotheses, findings and ranking', '/investigation'],
  ['Response & Report — Checklist, review and PDF preview', '/response'],
  ['Research Lab — Compare collection strategies', '/research'],
];

export function CommandPalette({ onClose, origin }) {
  const [query, setQuery] = useState('');
  const dialogRef = useRef(null);

  useEffect(() => {
    return () => origin.current?.focus?.();
  }, [origin]);

  const trapFocus = (e) => {
    if (e.key !== 'Tab' || !dialogRef.current) return;
    const focusable = [...dialogRef.current.querySelectorAll('button, input, a[href]')].filter((el) => !el.disabled);
    if (!focusable.length) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  const filtered = COMMANDS.filter(([title]) => title.toLowerCase().includes(query.toLowerCase()));

  return (
    <div className="overlay" onClick={onClose}>
      <section
        ref={dialogRef}
        onKeyDown={trapFocus}
        className="modal-panel"
        style={{ width: 'min(520px, 92vw)' }}
        role="dialog"
        aria-modal="true"
        aria-label="Workbench commands"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="section-header">
          <h2>Workbench commands</h2>
          <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
        <input
          autoFocus
          className="input"
          style={{ width: '100%', marginBottom: 10 }}
          aria-label="Search commands"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Jump to workspace view…"
        />
        <nav style={{ display: 'grid', gap: 4 }}>
          {filtered.map(([title, to]) => (
            <NavLink
              key={to}
              to={to}
              onClick={onClose}
              style={{
                padding: '7px 10px',
                borderRadius: 4,
                background: 'var(--surface-secondary)',
                color: 'var(--text-primary)',
                fontSize: 12,
              }}
            >
              {title}
            </NavLink>
          ))}
          {!filtered.length && <p className="muted">No matching views.</p>}
        </nav>
        <p className="muted" style={{ marginTop: 10 }}>
          Press Escape to close.
        </p>
      </section>
    </div>
  );
}
