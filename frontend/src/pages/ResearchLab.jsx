import React, { Suspense, lazy, useEffect, useState } from 'react';
import axios from 'axios';
import { api, fetchResearchVariations } from '../services/api.js';
import { useInvestigation } from '../context/InvestigationContext.jsx';
import { HelpTip } from '../components/common/HelpTip.jsx';
import { StatusBadge } from '../components/common/StatusBadge.jsx';
import { label, pct } from '../utils/format.js';

const ResearchCharts = lazy(() => import('../components/reports/ResearchCharts.jsx'));

export default function ResearchLab() {
  const { scenarios } = useInvestigation();
  const [selected, setSelected] = useState([]);
  const [dataset, setDataset] = useState('expanded');
  const [support, setSupport] = useState(0.8);
  const [risk, setRisk] = useState(0.2);
  const [costAware, setCostAware] = useState(true);
  const [costs, setCosts] = useState({ authentication: 3, file_activity: 5, network: 4 });
  const [variations, setVariations] = useState([]);
  const [variationId, setVariationId] = useState('');
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (scenarios.length && !selected.length) {
      setSelected(scenarios.map((s) => s.scenario_id));
    }
  }, [scenarios, selected.length]);

  useEffect(() => {
    const controller = new AbortController();
    fetchResearchVariations(controller.signal)
      .then((r) => setVariations(r.data))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  const run = async (overrideVariationId = variationId) => {
    try {
      setBusy(true);
      setError('');
      const payload = {
        dataset,
        support_threshold: Number(support),
        contradiction_risk_threshold: Number(risk),
        cost_aware: costAware,
        costs,
      };
      if (overrideVariationId) {
        payload.variation_id = overrideVariationId;
      } else {
        payload.scenarios = selected;
      }
      const r = await api.post('/research/compare', payload);
      setResult(r.data);
    } catch (e) {
      if (!axios.isCancel(e)) setError(e.response?.data?.detail?.message || e.message);
    } finally {
      setBusy(false);
    }
  };

  const reset = () => {
    setSelected(scenarios.map((x) => x.scenario_id));
    setDataset('expanded');
    setSupport(0.8);
    setRisk(0.2);
    setCostAware(true);
    setCosts({ authentication: 3, file_activity: 5, network: 4 });
    setVariationId('');
    setResult(null);
    setError('');
  };

  const download = (format) => {
    const fields = [
      'scenario',
      'base_scenario',
      'strategy',
      'collection_order',
      'sources_examined',
      'estimated_cost',
      'final_hypothesis',
      'final_support',
      'final_entropy',
      'entropy_reduction',
      'outcome',
      'expected_sufficient',
      'abstention_classification',
      'stop_reason',
      'premature_stop',
      'contradictory_evidence_uncollected',
    ];
    const data =
      format === 'json'
        ? JSON.stringify(result, null, 2)
        : [
            fields.join(','),
            ...result.results.map((r) =>
              fields
                .map((k) => `"${String(r[k] ?? '').replaceAll('"', '""')}"`)
                .join(',')
            ),
          ].join('\n');
    const url = URL.createObjectURL(
      new Blob([data], { type: format === 'json' ? 'application/json' : 'text/csv' })
    );
    const a = document.createElement('a');
    a.href = url;
    a.download = `axiom-research.${format}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const rows = result?.results || [];
  const chart = ['exhaustive', 'static', 'adaptive', 'adaptive_v2'].map((s) => {
    const group = rows.filter((r) => r.strategy === s);
    return {
      strategy: s,
      sources: group.length ? group.reduce((a, b) => a + b.sources_examined, 0) / group.length : 0,
      cost: group.length ? group.reduce((a, b) => a + b.estimated_cost, 0) / group.length : 0,
      entropy: group.length ? group.reduce((a, b) => a + b.final_entropy, 0) / group.length : 0,
      correct: group.filter((r) => r.outcome === 'correct').length,
      incorrect: group.filter((r) => r.outcome === 'incorrect').length,
      inconclusive: group.filter((r) => r.outcome === 'inconclusive').length,
    };
  });

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="page-header">
        <div>
          <h1>Research Lab</h1>
          <p className="muted">Empirical comparison of four evidence collection strategies under shared synthetic conditions.</p>
        </div>
        <div className="page-header-actions">
          {result && (
            <>
              <button type="button" className="btn btn-secondary" onClick={() => download('csv')}>
                Export CSV
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => download('json')}>
                Export JSON
              </button>
            </>
          )}
        </div>
      </div>

      <section className="section-block" style={{ display: 'grid', gap: 12 }}>
        <div className="grid-3">
          <fieldset style={{ border: '1px solid var(--border-subtle)', borderRadius: 4, padding: 10 }}>
            <legend className="muted" style={{ fontSize: 11 }}>Scenarios</legend>
            <div style={{ display: 'grid', gap: 5 }}>
              {scenarios.map((x) => (
                <label className="check-row" key={x.scenario_id}>
                  <input
                    type="checkbox"
                    disabled={Boolean(variationId)}
                    checked={selected.includes(x.scenario_id)}
                    onChange={(e) =>
                      setSelected(
                        e.target.checked
                          ? [...selected, x.scenario_id]
                          : selected.filter((v) => v !== x.scenario_id)
                      )
                    }
                  />
                  {x.display_name}
                </label>
              ))}
            </div>
          </fieldset>

          <div className="form-grid">
            <label className="field">
              <span>Dataset fixtures</span>
              <select className="select" value={dataset} onChange={(e) => setDataset(e.target.value)}>
                <option value="expanded">Expanded fixtures (V2.1)</option>
                <option value="original">Original fixtures (V1 baseline)</option>
              </select>
            </label>
            <label className="field">
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                Support threshold
                <HelpTip
                  label="Explain support threshold"
                  text="Minimum model support for automatic sufficiency in synthetic evaluation; not a probability of guilt."
                />
              </span>
              <input className="input mono" type="number" step="0.01" min="0.34" max="1" value={support} onChange={(e) => setSupport(e.target.value)} />
            </label>
            <label className="field">
              <span>Contradiction risk threshold</span>
              <input className="input mono" type="number" step="0.01" min="0" max="1" value={risk} onChange={(e) => setRisk(e.target.value)} />
            </label>
          </div>

          <div className="form-grid">
            <label className="field">
              <span>Ranking mode</span>
              <select className="select" value={costAware ? 'cost' : 'gain'} onChange={(e) => setCostAware(e.target.value === 'cost')}>
                <option value="cost">Information gain and cost</option>
                <option value="gain">Information gain only</option>
              </select>
            </label>
            {Object.entries(costs).map(([source, value]) => (
              <label className="field" key={source}>
                <span>{label(source)} cost (min)</span>
                <input
                  className="input mono"
                  type="number"
                  min="0"
                  max="10000"
                  disabled={Boolean(variationId)}
                  value={value}
                  onChange={(e) => setCosts({ ...costs, [source]: Number(e.target.value) })}
                />
              </label>
            ))}
          </div>
        </div>

        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn"
            disabled={busy || (!variationId && !selected.length)}
            onClick={() => run()}
          >
            {busy ? 'Running comparison…' : variationId ? 'Run selected variation' : 'Run comparison'}
          </button>
          {variationId && (
            <button type="button" className="btn btn-secondary" onClick={() => setVariationId('')}>
              Clear variation
            </button>
          )}
          <button type="button" className="btn btn-secondary" onClick={reset}>
            Reset controls
          </button>
          <span className="muted">
            Automatic sufficiency is not investigator review; compare only runs with matching dataset and cost assumptions.
          </span>
        </div>

        {error && <div className="notice-bar danger" role="alert">{error}</div>}
      </section>

      {result && (
        <>
          {result.applied_variation && (
            <div className="notice-bar info">
              <div>
                <strong>Executed variation: {result.applied_variation.display_name}</strong> · Base:{' '}
                {label(result.applied_variation.base_scenario)} · Sources available:{' '}
                {Object.entries(result.applied_variation.available_sources)
                  .filter(([, v]) => v)
                  .map(([k]) => label(k))
                  .join(', ')}{' '}
                · Costs: N={result.applied_variation.costs.network}m, A={result.applied_variation.costs.authentication}m, F=
                {result.applied_variation.costs.file_activity}m
                {result.applied_variation.inject_missing_baseline ? ' · Missing baseline context injected in memory' : ''}
              </div>
            </div>
          )}

          <section className="section-block" style={{ display: 'grid', gap: 10 }}>
            <div className="section-header">
              <div>
                <h2>Strategy comparison metrics</h2>
                <p>
                  Dataset: {result.configuration.dataset} (rule v{result.rule_version || '2.1.1'}) ·{' '}
                  {new Set(rows.map((x) => x.scenario)).size} selected scenarios ·{' '}
                  {result.tampering_detection.detected} / {result.tampering_detection.samples} modifications detected (
                  {result.tampering_detection.unchanged_controls_matched} unchanged controls matched)
                </p>
              </div>
            </div>

            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Strategy</th>
                    <th>Sources</th>
                    <th>Modeled cost</th>
                    <th>Correct</th>
                    <th>Incorrect</th>
                    <th>Inconclusive</th>
                    <th>Appropriate abst.</th>
                    <th>Unnecessary abst.</th>
                    <th>Premature stops</th>
                    <th>Unexamined contra.</th>
                    <th>Avg entropy</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(result.metrics).map(([key, m]) => (
                    <tr key={key}>
                      <td style={{ fontWeight: 600 }}>{label(key)}</td>
                      <td className="mono">{m.sources_examined} ({m.average_sources.toFixed(2)})</td>
                      <td className="mono">{m.estimated_cost} min</td>
                      <td className="mono">{pct(m.correct_rate)}</td>
                      <td className="mono">{pct(m.incorrect_rate)}</td>
                      <td className="mono">{pct(m.inconclusive_rate)}</td>
                      <td className="mono">{m.appropriate_abstentions ?? '—'}</td>
                      <td className="mono">{m.unnecessary_abstentions ?? '—'}</td>
                      <td className="mono">{m.premature_stops}</td>
                      <td className="mono">{m.unexamined_contradiction_count ?? '—'}</td>
                      <td className="mono">{chart.find((c) => c.strategy === key)?.entropy.toFixed(3)} b</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="notice-bar">
              <div>
                <strong>V1 vs. V2 trade-off:</strong> Adaptive V1 may stop earlier at lower cost but can miss a contradicting source (premature stop). Adaptive V2 preserves V1 sufficiency and delays stopping when contradiction risk exceeds threshold or an unexpected network transfer lacks file-activity corroboration—preventing premature errors while incurring the same modeled cost as exhaustive acquisition on these default cases.
              </div>
            </div>
          </section>

          <Suspense fallback={<div className="loading-skeleton">Loading research charts…</div>}>
            <ResearchCharts chart={chart} rows={rows} />
          </Suspense>

          <section className="section-block">
            <div className="section-header">
              <h2>Per-scenario strategy breakdown</h2>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Scenario</th>
                    <th>Strategy</th>
                    <th>Order</th>
                    <th>Sources</th>
                    <th>Cost</th>
                    <th>Leading</th>
                    <th>Support</th>
                    <th>Entropy</th>
                    <th>Reduction</th>
                    <th>Outcome</th>
                    <th>Stop reason</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={`${r.scenario}-${r.strategy}`}>
                      <td>{label(r.scenario)}</td>
                      <td>{label(r.strategy)}</td>
                      <td className="mono">{r.collection_order.map(label).join(' → ')}</td>
                      <td className="mono">{r.sources_examined}</td>
                      <td className="mono">{r.estimated_cost} m</td>
                      <td>{r.final_hypothesis ? label(r.final_hypothesis) : `Tied: ${(r.leading_hypotheses || []).map(label).join(' / ')}`}</td>
                      <td className="mono">{pct(r.final_support)}</td>
                      <td className="mono">{r.final_entropy.toFixed(3)}</td>
                      <td className="mono">{r.entropy_reduction.toFixed(3)}</td>
                      <td>
                        <StatusBadge
                          value={r.outcome}
                          tone={r.outcome === 'correct' ? 'success' : r.outcome === 'incorrect' ? 'danger' : 'warning'}
                        />
                        {r.contradictory_evidence_uncollected && (
                          <div className="muted" style={{ fontSize: 10 }}>later contradiction not collected</div>
                        )}
                      </td>
                      <td>{r.stop_reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}

      {variations.length > 0 && (
        <details className="section-block" open>
          <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: 13 }}>
            Experimental variations catalog ({variations.length} documented parameter sets)
          </summary>
          <div className="table-wrap" style={{ marginTop: 10 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>Variation</th>
                  <th>Base scenario</th>
                  <th>Costs (N / A / F)</th>
                  <th>Notes</th>
                  <th>Run</th>
                </tr>
              </thead>
              <tbody>
                {variations.map((v) => (
                  <tr key={v.variation_id} className={variationId === v.variation_id ? 'selected-row' : ''}>
                    <td style={{ fontWeight: 600 }}>{v.display_name}</td>
                    <td>{label(v.base_scenario)}</td>
                    <td className="mono">{v.costs.network} / {v.costs.authentication} / {v.costs.file_activity}</td>
                    <td className="text-secondary">{v.notes}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        disabled={busy}
                        onClick={() => {
                          setVariationId(v.variation_id);
                          setCosts(v.costs);
                          setSelected([v.base_scenario]);
                          run(v.variation_id);
                        }}
                      >
                        Run variation
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </div>
  );
}
