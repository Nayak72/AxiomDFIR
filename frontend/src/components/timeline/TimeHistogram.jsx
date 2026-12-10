import React, { useMemo } from 'react';
import { formatUtc } from '../../utils/format.js';

export function TimeHistogram({ events, activeRange, onSelectRange }) {
  const bins = useMemo(() => {
    const validTimes = (events || [])
      .map((e) => Date.parse(e.timestamp_utc))
      .filter((t) => Number.isFinite(t));
    if (!validTimes.length) return [];
    const min = Math.min(...validTimes);
    const max = Math.max(...validTimes);
    const count = Math.min(16, Math.max(4, validTimes.length));
    const span = Math.max(1000, max - min);
    const width = span / count;
    const buckets = Array.from({ length: count }, (_, i) => ({
      index: i,
      start: min + i * width,
      end: i === count - 1 ? max + 1 : min + (i + 1) * width,
      count: 0,
    }));
    for (const t of validTimes) {
      const idx = Math.min(count - 1, Math.floor((t - min) / width));
      buckets[idx].count += 1;
    }
    const maxCount = Math.max(...buckets.map((b) => b.count), 1);
    return buckets.map((b) => ({
      ...b,
      heightPct: b.count ? Math.max(14, Math.round((b.count / maxCount) * 100)) : 4,
      startIso: new Date(b.start).toISOString(),
      endIso: new Date(b.end).toISOString(),
    }));
  }, [events]);

  if (!bins.length) return null;

  return (
    <div style={{ display: 'grid', gap: 4 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="muted" style={{ fontSize: 11 }}>
          Event distribution ({events.length} events across {bins.length} intervals)
        </span>
        {activeRange && (
          <button type="button" className="table-link" style={{ fontSize: 11 }} onClick={() => onSelectRange(null)}>
            Clear interval selection
          </button>
        )}
      </div>
      <div className="histogram-bar-group" role="group" aria-label="Event distribution over time">
        {bins.map((b) => {
          const isActive = activeRange && activeRange.index === b.index;
          return (
            <button
              key={b.index}
              type="button"
              className={`histogram-bin ${isActive ? 'active' : ''}`}
              title={`${formatUtc(b.startIso)} – ${formatUtc(b.endIso)}: ${b.count} events`}
              aria-label={`${b.count} events near ${formatUtc(b.startIso)}`}
              onClick={() =>
                onSelectRange(
                  isActive ? null : { index: b.index, start: b.start, end: b.end }
                )
              }
            >
              <span style={{ height: `${b.heightPct}%` }} />
            </button>
          );
        })}
      </div>
    </div>
  );
}
