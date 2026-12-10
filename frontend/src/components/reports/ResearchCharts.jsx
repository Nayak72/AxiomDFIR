import React from 'react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, LineChart, Line, Legend } from 'recharts';
import { CHART_COLORS } from '../../utils/format.js';

export default function ResearchCharts({ chart, rows }) {
  const scenarios = [...new Set(rows.map((r) => r.scenario))];
  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div className="grid-2">
        <section className="section-block">
          <div className="section-header">
            <h3>Average evidence sources examined</h3>
          </div>
          <div style={{ height: 210 }}>
            <ResponsiveContainer>
              <BarChart data={chart}>
                <XAxis dataKey="strategy" stroke="#89959F" fontSize={11} />
                <YAxis stroke="#89959F" fontSize={11} />
                <Tooltip contentStyle={{ background: '#191D21', border: '1px solid #303840', fontSize: 12 }} />
                <Bar dataKey="sources" fill={CHART_COLORS.exhaustive} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="section-block">
          <div className="section-header">
            <h3>Average modeled cost (minutes)</h3>
          </div>
          <div style={{ height: 210 }}>
            <ResponsiveContainer>
              <BarChart data={chart}>
                <XAxis dataKey="strategy" stroke="#89959F" fontSize={11} />
                <YAxis stroke="#89959F" fontSize={11} />
                <Tooltip contentStyle={{ background: '#191D21', border: '1px solid #303840', fontSize: 12 }} />
                <Bar dataKey="cost" fill={CHART_COLORS.static} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <section className="section-block">
        <div className="section-header">
          <h3>Conclusion outcomes</h3>
        </div>
        <div style={{ height: 210 }}>
          <ResponsiveContainer>
            <BarChart data={chart}>
              <XAxis dataKey="strategy" stroke="#89959F" fontSize={11} />
              <YAxis allowDecimals={false} stroke="#89959F" fontSize={11} />
              <Tooltip contentStyle={{ background: '#191D21', border: '1px solid #303840', fontSize: 12 }} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              <Bar dataKey="correct" stackId="outcomes" fill={CHART_COLORS.correct} />
              <Bar dataKey="incorrect" stackId="outcomes" fill={CHART_COLORS.incorrect} />
              <Bar dataKey="inconclusive" stackId="outcomes" fill={CHART_COLORS.inconclusive} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="section-block">
        <div className="section-header">
          <div>
            <h3>Entropy progression by scenario</h3>
            <p>Each line follows one strategy across acquisition steps; stopping occurs at different steps.</p>
          </div>
        </div>
        <div className="grid-2">
          {scenarios.map((scenario) => {
            const scenarioRows = rows.filter((r) => r.scenario === scenario);
            const maxSteps = Math.max(...scenarioRows.map((r) => r.entropy_progression?.length || 0), 1);
            const series = Array.from({ length: maxSteps }, (_, i) => {
              const point = { step: i + 1 };
              for (const row of scenarioRows) {
                const entry = row.entropy_progression?.[i];
                if (entry) point[row.strategy] = entry.entropy_bits;
              }
              return point;
            });
            return (
              <div key={scenario} style={{ border: '1px solid var(--border-subtle)', padding: 10, borderRadius: 4 }}>
                <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, textTransform: 'capitalize' }}>
                  {scenario.replaceAll('_', ' ')}
                </div>
                <div style={{ height: 180 }}>
                  <ResponsiveContainer>
                    <LineChart data={series}>
                      <XAxis dataKey="step" stroke="#89959F" fontSize={11} />
                      <YAxis domain={[0, 1.65]} stroke="#89959F" fontSize={11} />
                      <Tooltip contentStyle={{ background: '#191D21', border: '1px solid #303840', fontSize: 11 }} />
                      {['exhaustive', 'static', 'adaptive', 'adaptive_v2'].map((strategy) => (
                        <Line
                          key={strategy}
                          dataKey={strategy}
                          stroke={CHART_COLORS[strategy]}
                          connectNulls={false}
                          strokeWidth={2}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}

export function EntropyHistory({ history }) {
  const points = history.map((h, i) => ({
    iteration: i + 1,
    entropy: Number(h.result.entropy_bits.toFixed(3)),
    account_compromise: Number(((h.result.posterior?.account_compromise || 0) * 100).toFixed(1)),
    insider_misuse: Number(((h.result.posterior?.insider_misuse || 0) * 100).toFixed(1)),
    authorized_backup: Number(((h.result.posterior?.authorized_backup || 0) * 100).toFixed(1)),
  }));
  return (
    <div className="grid-2">
      <div style={{ height: 210 }} role="img" aria-label="Posterior probability evolution across recorded iterations">
        <ResponsiveContainer>
          <LineChart data={points}>
            <XAxis dataKey="iteration" stroke="#89959F" fontSize={11} />
            <YAxis domain={[0, 100]} stroke="#89959F" fontSize={11} unit="%" />
            <Tooltip contentStyle={{ background: '#191D21', border: '1px solid #303840', fontSize: 11 }} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Line type="linear" dataKey="account_compromise" name="Account compromise %" stroke={CHART_COLORS.account_compromise} dot />
            <Line type="linear" dataKey="insider_misuse" name="Insider misuse %" stroke={CHART_COLORS.insider_misuse} dot />
            <Line type="linear" dataKey="authorized_backup" name="Authorized backup %" stroke={CHART_COLORS.authorized_backup} dot />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div style={{ height: 210 }} role="img" aria-label="Entropy across recorded investigation iterations">
        <ResponsiveContainer>
          <LineChart data={points}>
            <XAxis dataKey="iteration" stroke="#89959F" fontSize={11} />
            <YAxis domain={[0, 1.65]} stroke="#89959F" fontSize={11} />
            <Tooltip contentStyle={{ background: '#191D21', border: '1px solid #303840', fontSize: 11 }} />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            <Line type="linear" dataKey="entropy" name="Shannon entropy (bits)" stroke={CHART_COLORS.exhaustive} dot />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
