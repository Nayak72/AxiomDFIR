import React from 'react';
import { CHART_COLORS, label, pct } from '../../utils/format.js';

export function ProbabilityBars({ result }) {
  if (!result?.posterior) return null;
  return (
    <div className="prob-list">
      {Object.entries(result.posterior).map(([key, val]) => (
        <div key={key}>
          <div className="prob-row-head">
            <span style={{ textTransform: 'capitalize' }}>{label(key)}</span>
            <strong className="mono">{pct(val)}</strong>
          </div>
          <div className="prob-track" role="progressbar" aria-valuenow={Math.round(val * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={`${label(key)} model support`}>
            <div
              className="prob-fill"
              style={{
                width: pct(val),
                background: CHART_COLORS[key] || 'var(--accent-primary)',
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
