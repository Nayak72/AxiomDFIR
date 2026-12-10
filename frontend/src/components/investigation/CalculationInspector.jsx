import React from 'react';
import { label, pct } from '../../utils/format.js';

export function CalculationInspector({ result }) {
  if (!result) return null;
  const steps = result.calculation_steps || [];
  const recs = result.recommendations || [];

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="notice-bar">
        <span>
          Bayes update: posterior = normalize(prior × likelihood). Unknown observations do not modify support. Entropy H(p) = −Σ p log₂(p); Information Gain IG = H(p) − E[H(p | outcome)].
        </span>
      </div>

      {steps.length === 0 ? (
        <p className="muted">No informative categorical observations have modified equal priors (33.3% each).</p>
      ) : (
        <div style={{ display: 'grid', gap: 8 }}>
          <h3 style={{ fontSize: 13 }}>Sequential Bayesian update steps</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Outcome</th>
                  <th>Hypothesis</th>
                  <th>Prior</th>
                  <th>Likelihood</th>
                  <th>Weighted</th>
                  <th>Normalizer</th>
                  <th>Posterior</th>
                </tr>
              </thead>
              <tbody>
                {steps.map((step) =>
                  Object.keys(step.prior).map((h, idx) => (
                    <tr key={`${step.source}-${h}`}>
                      {idx === 0 && (
                        <>
                          <td rowSpan={3} style={{ fontWeight: 600 }}>{label(step.source)}</td>
                          <td rowSpan={3}>{label(step.outcome)}</td>
                        </>
                      )}
                      <td>{label(h)}</td>
                      <td className="mono">{step.prior[h].toFixed(4)}</td>
                      <td className="mono">{step.likelihoods[h].toFixed(4)}</td>
                      <td className="mono">{step.weighted[h].toFixed(5)}</td>
                      {idx === 0 && <td rowSpan={3} className="mono">{step.normalizer.toFixed(5)}</td>}
                      <td className="mono" style={{ fontWeight: 600 }}>{pct(step.posterior[h])}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {recs.length > 0 && (
        <div style={{ display: 'grid', gap: 8 }}>
          <h3 style={{ fontSize: 13 }}>Candidate source expected information gain</h3>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Current H(p)</th>
                  <th>Expected H(p|X)</th>
                  <th>IG (bits)</th>
                  <th>Cost (min)</th>
                  <th>Priority</th>
                  <th>Contradiction risk</th>
                </tr>
              </thead>
              <tbody>
                {recs.map((r) => (
                  <tr key={r.source_type}>
                    <td>{label(r.source_type)}</td>
                    <td className="mono">{result.entropy_bits.toFixed(3)}</td>
                    <td className="mono">{r.expected_posterior_entropy_bits.toFixed(3)}</td>
                    <td className="mono">{r.information_gain_bits.toFixed(3)}</td>
                    <td className="mono">{r.estimated_cost_minutes}</td>
                    <td className="mono">{r.priority_score.toFixed(4)}</td>
                    <td className="mono">
                      {r.potential_contradiction_risk == null ? 'Tied' : pct(r.potential_contradiction_risk)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
