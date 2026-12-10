export const CHART_COLORS = {
  account_compromise: '#77CDBB',
  insider_misuse: '#8DAAC6',
  authorized_backup: '#D2AE71',
  correct: '#79BF9E',
  incorrect: '#D97777',
  inconclusive: '#D2AE71',
  exhaustive: '#77CDBB',
  static: '#8DAAC6',
  adaptive: '#D2AE71',
  adaptive_v2: '#D97777',
};

export const label = (value) => String(value || '').replaceAll('_', ' ');

export const pct = (n) => `${(Number(n || 0) * 100).toFixed(1)}%`;

export const leadingText = (r) => {
  if (!r) return 'No assessment';
  if (r.leading_hypothesis) return label(r.leading_hypothesis);
  if (r.leading_hypotheses?.length) return `Tied: ${r.leading_hypotheses.map(label).join(' / ')}`;
  return 'No leading explanation';
};

export const shortId = (id) => (id ? String(id).split('-')[0].toUpperCase() : '');

export const formatBytes = (bytes) => {
  const n = Number(bytes || 0);
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toFixed(2)} GB`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)} MB`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)} KB`;
  return `${n} B`;
};

export const formatUtc = (ts) => {
  if (!ts) return '—';
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return String(ts);
  return d.toISOString().replace('T', ' ').slice(0, 19) + ' UTC';
};

export const sourceStatusLabel = (st) => {
  if (!st) return 'Unknown';
  if (!st.authorized) return 'Unauthorized';
  if (st.examination_status === 'replacement_required') return 'Replacement needed';
  if (st.examination_status === 'examined_informative') {
    return st.available ? 'Informative' : 'Informative (closed)';
  }
  if (st.examination_status === 'examined_inconclusive') return 'Inconclusive';
  if (!st.available) return 'Unavailable';
  return 'Not collected';
};

export const sourceStatusTone = (st) => {
  if (!st) return 'default';
  if (!st.authorized || st.examination_status === 'replacement_required') return 'danger';
  if (st.examination_status === 'examined_informative') return 'success';
  if (st.examination_status === 'examined_inconclusive') return 'warning';
  if (!st.available) return 'default';
  return 'info';
};

export function downloadCsvTemplate(source) {
  const templates = {
    authentication: 'event_id,timestamp,username,hostname,source_ip,status,source_known\n',
    file_activity: 'event_id,timestamp,username,hostname,file_name,operation,sensitive,access_type,expected_activity\n',
    network: 'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\n',
  };
  const url = URL.createObjectURL(new Blob([templates[source] || ''], { type: 'text/csv' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = `${source}-template.csv`;
  a.click();
  URL.revokeObjectURL(url);
}
