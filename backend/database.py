import os, sqlite3
from pathlib import Path
ROOT=Path(os.environ.get('AXIOM_STORAGE',Path(__file__).parent/'storage')).resolve()
ROOT.mkdir(parents=True,exist_ok=True)
DB=ROOT/'axiom.sqlite3'
def connect():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c

def init():
 with connect() as c:
  c.executescript('''
  CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,name TEXT NOT NULL,description TEXT NOT NULL,created_at TEXT NOT NULL,scenario TEXT, sources TEXT NOT NULL, review TEXT, response TEXT);
  CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,original_filename TEXT NOT NULL,stored_filename TEXT NOT NULL,source_type TEXT NOT NULL,metadata TEXT NOT NULL,sha256 TEXT NOT NULL,integrity_status TEXT NOT NULL,uploaded_at TEXT NOT NULL, file_size INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,evidence_id TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,source_type TEXT NOT NULL,timestamp_utc TEXT NOT NULL,raw_reference TEXT NOT NULL,details TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS custody_history(id TEXT PRIMARY KEY,evidence_id TEXT NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,action TEXT NOT NULL,performed_by TEXT NOT NULL,timestamp TEXT NOT NULL,details TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS investigation_results(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,signature TEXT NOT NULL,timestamp TEXT NOT NULL,result TEXT NOT NULL);
  ''')

  columns={row['name'] for row in c.execute('PRAGMA table_info(cases)')}
  if 'case_metadata' not in columns: c.execute("ALTER TABLE cases ADD COLUMN case_metadata TEXT NOT NULL DEFAULT '{}' ")
  columns={row['name'] for row in c.execute('PRAGMA table_info(evidence)')}
  if 'current_sha256' not in columns: c.execute('ALTER TABLE evidence ADD COLUMN current_sha256 TEXT')
  if 'verified_at' not in columns: c.execute('ALTER TABLE evidence ADD COLUMN verified_at TEXT')
  if 'replaces_evidence_id' not in columns: c.execute('ALTER TABLE evidence ADD COLUMN replaces_evidence_id TEXT')
  if 'is_active' not in columns: c.execute('ALTER TABLE evidence ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1')
  if 'recovery_method' not in columns: c.execute('ALTER TABLE evidence ADD COLUMN recovery_method TEXT')
  if 'recovered_by' not in columns: c.execute('ALTER TABLE evidence ADD COLUMN recovered_by TEXT')
  c.execute('CREATE INDEX IF NOT EXISTS idx_evidence_case_sha ON evidence(case_id, sha256, is_active)')
  # Safely deactivate any legacy duplicate active copies before enforcing partial unique active hash constraint
  dups = c.execute(
      'SELECT id, case_id, sha256 FROM evidence WHERE is_active=1 ORDER BY uploaded_at, rowid'
  ).fetchall()
  seen_active = set()
  for row in dups:
   key = (row['case_id'], row['sha256'])
   if key in seen_active:
    c.execute('UPDATE evidence SET is_active=0 WHERE id=?', (row['id'],))
   else:
    seen_active.add(key)
  c.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_evidence_unique_active_sha ON evidence(case_id, sha256) WHERE is_active=1')
