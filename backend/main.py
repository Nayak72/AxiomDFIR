import hashlib, io, json, os, re, shutil, sqlite3, uuid, math, ipaddress
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from database import ROOT, connect, init
from parsing import parse, observations, evaluate_rules, event_fingerprint, human_event_description
from reporting import make_report
from findings import extract_findings
from model import CONFIG, HYPOTHESES, MODEL, COSTS, RULES, evaluate_hypotheses, entropy, rank_sources, calculation_steps

init()
app = FastAPI(title='AxiomDFIR', version='2.1.0')
MODEL_VERSION = '1.0.0'


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
    fields = [{'location': list(e['loc']), 'message': e['msg'], 'type': e['type']} for e in exc.errors()]
    return JSONResponse(
        status_code=422,
        content={'detail': {'code': 'VALIDATION_ERROR', 'message': 'Request validation failed', 'fields': fields}},
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get('AXIOM_ORIGINS', 'http://localhost:5173,http://127.0.0.1:5173').split(','),
    allow_methods=['*'],
    allow_headers=['*'],
    expose_headers=[
        'Content-Disposition',
        'X-Axiom-Snapshot-Id',
        'X-Axiom-Case-Id',
        'X-Axiom-Assessment-Revision',
        'X-Axiom-Workspace-Revision',
        'X-Axiom-Report-Type',
        'X-Axiom-Generated-At',
        'X-Axiom-Review-Freshness',
        'X-Axiom-Integrity-Changed',
    ],
)

DATA = Path(__file__).resolve().parents[1] / 'datasets'
MAX = int(os.environ.get('AXIOM_MAX_UPLOAD_BYTES', '5242880'))


def uid():
    return str(uuid.uuid4())


def now():
    return datetime.now(timezone.utc).isoformat()


def fail(message, status=400, code='INVALID_REQUEST'):
    raise HTTPException(status_code=status, detail={'code': code, 'message': message, 'fields': []})


def _parse_utc(ts):
    return datetime.fromisoformat(str(ts).replace('Z', '+00:00')).astimezone(timezone.utc)


def _normalize_sources(raw_sources: dict) -> dict:
    out = {}
    for s, default_cost in COSTS.items():
        conf = dict(raw_sources.get(s) or {})
        out[s] = {
            'available': bool(conf.get('available', True)),
            'authorized': bool(conf.get('authorized', True)),
            'cost': float(conf.get('cost', default_cost)),
            'no_additional_evidence': bool(conf.get('no_additional_evidence', False)),
            'supplementary_available': bool(conf.get('supplementary_available', False)),
        }
    return out


def getcase(case_id):
    with connect() as c:
        row = c.execute('SELECT * FROM cases WHERE id=?', (case_id,)).fetchone()
    if not row:
        fail('Case not found', 404)
    d = dict(row)
    d['case_metadata'] = json.loads(d.get('case_metadata') or '{}')
    d['sources'] = _normalize_sources(json.loads(d['sources']))
    d['review'] = json.loads(d['review']) if d['review'] else None
    d['response'] = json.loads(d['response']) if d['response'] else None
    return d


def getev(eid):
    with connect() as c:
        row = c.execute('SELECT * FROM evidence WHERE id=?', (eid,)).fetchone()
    if not row:
        fail('Evidence not found', 404)
    d = dict(row)
    d['metadata'] = json.loads(d['metadata'])
    d['is_active'] = bool(d.get('is_active', 1))
    return d


def public(e):
    e = dict(e)
    e.pop('stored_filename', None)
    return e


def path(e):
    return ROOT / 'evidence' / e['case_id'] / e['id'] / e['stored_filename']


def custody(c, eid, action, details='', actor='system'):
    c.execute('INSERT INTO custody_history VALUES(?,?,?,?,?,?)', (uid(), eid, action, actor, now(), details))


def mark_stale(c, case_id, reason):
    row = c.execute('SELECT review,response FROM cases WHERE id=?', (case_id,)).fetchone()
    if not row:
        return
    values = []
    for field in ('review', 'response'):
        obj = json.loads(row[field]) if row[field] else None
        if obj:
            obj.update({'fresh': False, 'stale_reason': reason})
            if field == 'review' and isinstance(obj.get('contradiction_dispositions'), list):
                for disp in obj['contradiction_dispositions']:
                    disp['fresh'] = False
        values.append(json.dumps(obj) if obj else None)
    c.execute('UPDATE cases SET review=?,response=? WHERE id=?', (*values, case_id))


def verify(eid, record=True):
    e = getev(eid)
    p = path(e)
    h = hashlib.sha256()
    try:
        with p.open('rb') as f:
            for chunk in iter(lambda: f.read(65536), b''):
                h.update(chunk)
        status = 'VERIFIED' if h.hexdigest() == e['sha256'] else 'HASH_MISMATCH'
    except FileNotFoundError:
        status = 'MISSING'
    except OSError:
        status = 'READ_ERROR'
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        current = c.execute('SELECT integrity_status, is_active FROM evidence WHERE id=?', (eid,)).fetchone()
        if not current:
            fail('Evidence not found', 404)
        changed = status != current['integrity_status']
        c.execute(
            'UPDATE evidence SET integrity_status=?,current_sha256=?,verified_at=? WHERE id=?',
            (status, h.hexdigest() if status in ('VERIFIED', 'HASH_MISMATCH') else None, now(), eid),
        )
        if record or changed:
            custody(c, eid, 'INTEGRITY_VERIFIED' if status == 'VERIFIED' else 'INTEGRITY_FAILED', status)
        if changed and current['is_active']:
            mark_stale(c, e['case_id'], 'Evidence integrity changed')
    return status


def verify_case(case_id, active_only=True):
    getcase(case_id)
    with connect() as c:
        q = 'SELECT id FROM evidence WHERE case_id=?' + (' AND is_active=1' if active_only else '')
        ids = [row['id'] for row in c.execute(q, (case_id,))]
    changed = False
    for eid in ids:
        before = getev(eid)['integrity_status']
        after = verify(eid, record=False)
        if before != after:
            changed = True
    return changed


def _list_evidence_raw(case_id, include_inactive=True):
    getcase(case_id)
    with connect() as c:
        q = 'SELECT * FROM evidence WHERE case_id=?' + ('' if include_inactive else ' AND is_active=1') + ' ORDER BY uploaded_at, rowid'
        rows = [dict(r) for r in c.execute(q, (case_id,)).fetchall()]
        counts = dict(c.execute('SELECT evidence_id, COUNT(*) FROM events WHERE case_id=? GROUP BY evidence_id', (case_id,)).fetchall())
    superseded_by = {}
    for r in rows:
        if r.get('replaces_evidence_id'):
            superseded_by[r['replaces_evidence_id']] = r['id']
    out = []
    for idx, r in enumerate(rows, 1):
        r['metadata'] = json.loads(r['metadata'])
        r['is_active'] = bool(r.get('is_active', 1))
        r['display_id'] = f'EVD-{idx:03d}'
        r['event_count'] = counts.get(r['id'], 0)
        r['superseded_by'] = superseded_by.get(r['id'])
        out.append(public(r))
    return out


def _case_display_ref(case):
    slug = re.sub(r'[^A-Za-z0-9]+', '-', case['name']).strip('-').upper()[:20]
    short = case['id'].split('-')[0].upper()
    return f'{slug or "CASE"}-{short}'


def _evidence_display_map(case_id):
    return {e['id']: e['display_id'] for e in _list_evidence_raw(case_id, include_inactive=True)}


def upload(
    case_id,
    source,
    filename,
    data,
    meta,
    confirm_source_available=False,
    replace_evidence_id=None,
    recovery_method='',
    acquisition_origin='manual',
):
    case = getcase(case_id)
    if source not in COSTS:
        fail('Unsupported evidence category')
    src_conf = case['sources'][source]
    if not src_conf['authorized']:
        fail(f"Source '{source}' is marked unauthorized in saved case settings. Update case authorization before acquiring evidence.")
    if not data:
        fail('Empty evidence file')
    if len(data) > MAX:
        fail('File exceeds upload size limit', 413)

    digest = hashlib.sha256(data).hexdigest()

    # Check active matching hash on disk before treating as duplicate or recovery
    if not replace_evidence_id:
        with connect() as c:
            dup = c.execute(
                'SELECT id FROM evidence WHERE case_id=? AND sha256=? AND is_active=1',
                (case_id, digest),
            ).fetchone()
        if dup:
            live_status = verify(dup['id'], record=False)
            if live_status == 'VERIFIED':
                return {'duplicate': True, 'existing_evidence_id': dup['id'], 'integrity_status': 'VERIFIED'}
            return {
                'duplicate': False,
                'recovery_available': True,
                'existing_evidence_id': dup['id'],
                'integrity_status': live_status,
                'message': f'Existing active evidence ({live_status}) shares this SHA-256. Use explicit recovery to replace it while preserving custody history.',
            }

    if replace_evidence_id:
        return recover_evidence(
            eid=replace_evidence_id,
            case_id=case_id,
            filename=filename,
            data=data,
            collector=meta.get('collector', 'unknown'),
            recovery_method=recovery_method or meta.get('acquisition_method') or 'Trusted byte re-acquisition',
            acquired_at=meta.get('acquired_at') or now(),
            provenance_notes=meta.get('provenance_notes', ''),
            source_description=meta.get('source_description', ''),
            confirm_source_available=confirm_source_available,
        )

    if not src_conf['available']:
        if not confirm_source_available:
            fail(
                f"Source '{source}' is marked unavailable in saved case settings. Confirm availability or update source settings before registering evidence."
            )
        src_conf['available'] = True

    try:
        rows = parse(data, source, filename)
    except ValueError as e:
        fail(str(e))

    eid = uid()
    folder = ROOT / 'evidence' / case_id / eid
    folder.mkdir(parents=True)
    stored = 'original.bin'
    target = folder / stored
    try:
        target.write_bytes(data)
        with connect() as c:
            c.execute('BEGIN IMMEDIATE')
            # Clear no_additional_evidence / supplementary_available flag when new evidence is registered
            updated_sources = dict(case['sources'])
            updated_sources[source] = {
                **src_conf,
                'available': True,
                'no_additional_evidence': False,
                'supplementary_available': False,
            }
            c.execute('UPDATE cases SET sources=? WHERE id=?', (json.dumps(updated_sources), case_id))
            c.execute(
                'INSERT INTO evidence(id,case_id,original_filename,stored_filename,source_type,metadata,sha256,integrity_status,uploaded_at,file_size,current_sha256,verified_at,replaces_evidence_id,is_active,recovery_method,recovered_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,NULL,1,NULL,NULL)',
                (
                    eid,
                    case_id,
                    Path(filename).name,
                    stored,
                    source,
                    json.dumps({**meta, 'acquisition_origin': acquisition_origin}),
                    digest,
                    'VERIFIED',
                    now(),
                    len(data),
                    digest,
                    now(),
                ),
            )
            custody(c, eid, 'EVIDENCE_REGISTERED', f'Source: {source}; origin: {acquisition_origin}', actor=meta.get('collector', 'unknown'))
            custody(c, eid, 'HASH_CALCULATED', digest)
            custody(c, eid, 'ANALYSIS_STARTED')
            for row in rows:
                c.execute(
                    'INSERT INTO events VALUES(?,?,?,?,?,?,?)',
                    (uid(), case_id, eid, source, row['timestamp_utc'], row['raw_reference'], json.dumps(row['details'])),
                )
            custody(c, eid, 'ANALYSIS_COMPLETED', f'{len(rows)} records')
            mark_stale(c, case_id, 'New evidence registered')
    except sqlite3.IntegrityError:
        shutil.rmtree(folder, ignore_errors=True)
        with connect() as c:
            dup = c.execute(
                'SELECT id FROM evidence WHERE case_id=? AND sha256=? AND is_active=1',
                (case_id, digest),
            ).fetchone()
        if dup:
            live_status = verify(dup['id'], record=False)
            if live_status == 'VERIFIED':
                return {'duplicate': True, 'existing_evidence_id': dup['id'], 'integrity_status': 'VERIFIED'}
            return {
                'duplicate': False,
                'recovery_available': True,
                'existing_evidence_id': dup['id'],
                'integrity_status': live_status,
                'message': f'Existing active evidence ({live_status}) shares this SHA-256. Use explicit recovery to replace it while preserving custody history.',
            }
        raise
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    created = next(x for x in _list_evidence_raw(case_id) if x['id'] == eid)
    return created


def recover_evidence(
    eid,
    case_id,
    filename,
    data,
    collector,
    recovery_method,
    acquired_at,
    provenance_notes='',
    source_description='',
    confirm_source_available=False,
):
    old = getev(eid)
    if case_id and old['case_id'] != case_id:
        fail('Cross-case evidence recovery is not permitted', 400)
    cid = old['case_id']
    case = getcase(cid)
    source = old['source_type']
    src_conf = case['sources'][source]
    if not src_conf['authorized']:
        fail(f"Source '{source}' is marked unauthorized in case settings; recovery cannot proceed.")
    if not src_conf['available'] and not confirm_source_available:
        fail(
            f"Source '{source}' is marked unavailable in saved case settings. Confirm that replacement evidence is now available before recovering."
        )
    if not old['is_active']:
        fail('Cannot recover an already superseded evidence item; recover the current active copy instead.')
    if not data:
        fail('Replacement evidence file is empty')
    if len(data) > MAX:
        fail('Replacement file exceeds upload size limit', 413)
    if not str(collector or '').strip() or not str(recovery_method or '').strip():
        fail('Collector and recovery method are required for evidence recovery')

    live_status = verify(eid, record=False)
    if live_status == 'VERIFIED':
        fail('Evidence integrity is currently VERIFIED; recovery applies only to MISSING, HASH_MISMATCH, or READ_ERROR items.')

    digest = hashlib.sha256(data).hexdigest()
    if digest != old['sha256']:
        fail('Replacement SHA-256 does not match the registered reference hash; register distinct files as new evidence.')

    try:
        rows = parse(data, source, filename or old['original_filename'])
    except ValueError as e:
        fail(str(e))

    new_eid = uid()
    folder = ROOT / 'evidence' / cid / new_eid
    folder.mkdir(parents=True)
    stored = 'original.bin'
    target = folder / stored
    new_meta = {
        **old['metadata'],
        'source_description': source_description or old['metadata'].get('source_description', ''),
        'collector': collector,
        'acquisition_method': recovery_method,
        'acquired_at': acquired_at,
        'provenance_notes': provenance_notes or old['metadata'].get('provenance_notes', ''),
        'recovered_from_evidence_id': eid,
        'recovered_from_integrity_status': live_status,
    }
    try:
        target.write_bytes(data)
        with connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if not src_conf['available'] and confirm_source_available:
                updated_sources = dict(case['sources'])
                updated_sources[source] = {**src_conf, 'available': True}
                c.execute('UPDATE cases SET sources=? WHERE id=?', (json.dumps(updated_sources), cid))
            # Atomically supersede old copy ONLY after verifying/parsing/writing replacement
            cur = c.execute('UPDATE evidence SET is_active=0 WHERE id=? AND case_id=? AND is_active=1', (eid, cid))
            if cur.rowcount != 1:
                raise HTTPException(status_code=409, detail={'code': 'CONFLICT', 'message': 'Evidence item was concurrently modified', 'fields': []})
            c.execute(
                'INSERT INTO evidence(id,case_id,original_filename,stored_filename,source_type,metadata,sha256,integrity_status,uploaded_at,file_size,current_sha256,verified_at,replaces_evidence_id,is_active,recovery_method,recovered_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,1,?,?)',
                (
                    new_eid,
                    cid,
                    Path(filename or old['original_filename']).name,
                    stored,
                    source,
                    json.dumps(new_meta),
                    digest,
                    'VERIFIED',
                    now(),
                    len(data),
                    digest,
                    now(),
                    eid,
                    recovery_method,
                    collector,
                ),
            )
            custody(c, eid, 'SUPERSEDED_BY_RECOVERY', f'Superseded by recovered copy {new_eid} ({recovery_method})', actor=collector)
            custody(c, new_eid, 'RECOVERY_REGISTERED', f'Recovered from {eid} ({live_status}) via {recovery_method}', actor=collector)
            custody(c, new_eid, 'HASH_CALCULATED', digest)
            custody(c, new_eid, 'ANALYSIS_COMPLETED', f'{len(rows)} records')
            for row in rows:
                c.execute(
                    'INSERT INTO events VALUES(?,?,?,?,?,?,?)',
                    (uid(), cid, new_eid, source, row['timestamp_utc'], row['raw_reference'], json.dumps(row['details'])),
                )
            mark_stale(c, cid, 'Evidence recovered and replaced')
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    assess(cid, save=True, check_integrity=False)
    recovered = next(x for x in _list_evidence_raw(cid) if x['id'] == new_eid)
    return {'recovered': True, 'replaced_evidence_id': eid, 'evidence': recovered}


def events(case_id, valid_only=True, active_only=True):
    getcase(case_id)
    display_map = _evidence_display_map(case_id)
    with connect() as c:
        q = (
            'SELECT events.*, evidence.integrity_status, evidence.is_active '
            'FROM events JOIN evidence ON evidence.id=events.evidence_id '
            'WHERE events.case_id=?'
        )
        if active_only:
            q += ' AND evidence.is_active=1'
        q += ' ORDER BY timestamp_utc, id'
        rows = c.execute(q, (case_id,)).fetchall()
    result = []
    seen = {}
    for r in rows:
        e = dict(r)
        e['details'] = json.loads(e['details'])
        e['valid'] = e['integrity_status'] == 'VERIFIED'
        e['is_active'] = bool(e.get('is_active', 1))
        if valid_only and not e['valid']:
            continue
        key = event_fingerprint(e['source_type'], e['details'], e['timestamp_utc']) + (e['valid'],)
        ref = {
            'evidence_id': e['evidence_id'],
            'evidence_display_id': display_map.get(e['evidence_id'], e['evidence_id'][:8]),
            'event_id': e['id'],
            'raw_reference': e['raw_reference'],
            'valid': e['valid'],
        }
        if key in seen:
            existing = seen[key]
            existing['source_references'].append(ref)
            for field in (
                'source_known',
                'expected_transfer',
                'expected_destination',
                'expected_activity',
                'sensitive',
                'access_type',
                'authorization_reference',
                'job_status',
            ):
                old = str(existing['details'].get(field, '')).strip().lower()
                new = str(e['details'].get(field, '')).strip().lower()
                if old and new and old != new:
                    existing.setdefault('conflicting_fields', []).append(field)
                elif not old and new:
                    existing['details'][field] = e['details'][field]
            continue
        d = e['details']
        subtype = (
            d.get('status')
            if e['source_type'] == 'authentication'
            else d.get('operation')
            if e['source_type'] == 'file_activity'
            else d.get('direction')
        )
        e.update({
            'event_id': e['id'],
            'evidence_display_id': display_map.get(e['evidence_id'], e['evidence_id'][:8]),
            'original_timestamp': d.get('timestamp'),
            'event_type': f"{e['source_type']}_{subtype or 'unknown'}",
            'hostname': d.get('hostname'),
            'username': d.get('username'),
            'source_ip': d.get('source_ip'),
            'destination_ip': d.get('destination_ip'),
            'description': human_event_description(e['source_type'], d),
        })
        e['source_references'] = [ref]
        seen[key] = e
        result.append(e)

    candidates = {}
    for key, event in seen.items():
        candidates.setdefault(key[:2] + key[3:], []).append(event)
    for group in candidates.values():
        if len(group) > 1:
            for item in group:
                item['possible_duplicate_event_ids'] = [other['id'] for other in group if other is not item]
    return result


def classify_event_relevance(items, scope):
    """Classify each event as directly_relevant, contextually_relevant, or background with explicit explanations."""
    scope = scope or {}
    target_host = (scope.get('target_hostname') or '').strip()
    target_acc = (scope.get('account') or '').strip()
    target_dest = (scope.get('destination_ip') or '').strip()
    start_time = (scope.get('start_time') or '').strip()
    end_time = (scope.get('end_time') or '').strip()

    has_any_scope = any([target_host, target_acc, target_dest, start_time, end_time])
    has_entities = any([target_host, target_acc, target_dest])

    classified = [dict(e) for e in items]
    if not has_any_scope:
        for e in classified:
            e['relevance_level'] = 'directly_relevant'
            e['in_scope'] = True
            e['relevance_explanation'] = 'No case scope restrictions configured; all valid events are directly evaluated.'
        return classified

    def in_window(ts):
        return (not start_time or ts >= start_time) and (not end_time or ts <= end_time)

    # Pass 1: Directly relevant events
    direct = []
    for e in classified:
        d = e['details']
        ts = e.get('timestamp_utc') or d.get('timestamp', '')
        src = e['source_type']
        host = (d.get('hostname') or '').strip()
        user = (d.get('username') or '').strip()
        dest = (d.get('destination_ip') or '').strip()
        src_ip = (d.get('source_ip') or '').strip()

        if not in_window(ts):
            e['_direct'] = False
            continue

        if not has_entities:
            e['_direct'] = True
            e['relevance_level'] = 'directly_relevant'
            e['in_scope'] = True
            e['relevance_explanation'] = 'Occurred within the configured investigation time window.'
            direct.append(e)
            continue

        is_direct = False
        reasons = []
        if src == 'authentication':
            host_ok = (not target_host) or (host.casefold() == target_host.casefold())
            acc_ok = (not target_acc) or (user.casefold() == target_acc.casefold())
            # Must match at least one entity applicable to auth (host or account), never only timestamp or destination_ip
            if host_ok and acc_ok and (target_host or target_acc):
                is_direct = True
                if target_acc:
                    reasons.append(f'account={target_acc}')
                if target_host:
                    reasons.append(f'host={target_host}')
        elif src == 'file_activity':
            host_ok = (not target_host) or (host.casefold() == target_host.casefold())
            acc_ok = (not target_acc) or (user.casefold() == target_acc.casefold())
            dest_ok = (not target_dest) or (not dest) or (dest == target_dest)
            # If only target_dest is set, require record destination_ip to actually match target_dest
            dest_anchor = (not target_host and not target_acc)
            if dest_anchor:
                is_direct = bool(dest and dest == target_dest)
                if is_direct:
                    reasons.append(f'destination={target_dest}')
            elif host_ok and acc_ok and dest_ok:
                is_direct = True
                if target_acc:
                    reasons.append(f'account={target_acc}')
                if target_host:
                    reasons.append(f'host={target_host}')
        elif src == 'network':
            host_ok = (not target_host) or (host.casefold() == target_host.casefold())
            dest_ok = (not target_dest) or (dest == target_dest or src_ip == target_dest)
            if (target_host or target_dest) and host_ok and dest_ok:
                is_direct = True
                if target_host:
                    reasons.append(f'host={target_host}')
                if target_dest:
                    reasons.append(f'destination={target_dest}')

        e['_direct'] = is_direct
        if is_direct:
            e['relevance_level'] = 'directly_relevant'
            e['in_scope'] = True
            e['relevance_explanation'] = f'Directly matches case scope ({", ".join(reasons)}).'
            direct.append(e)

    # Collect anchors from directly relevant records for deterministic contextual correlation
    relevant_hosts = {target_host.casefold()} if target_host else {
        (e['details'].get('hostname') or '').casefold() for e in direct if e['details'].get('hostname')
    }
    direct_sessions = {
        ((e['details'].get('hostname') or '').casefold(), e['details'].get('session_id'))
        for e in direct if e['details'].get('session_id')
    }
    direct_net_flows = [
        (
            (e['details'].get('hostname') or '').casefold(),
            e['details'].get('destination_ip'),
            _parse_utc(e.get('timestamp_utc') or e['details']['timestamp']),
        )
        for e in direct
        if e['source_type'] == 'network' and e['details'].get('direction') == 'outbound'
    ]
    direct_times = [_parse_utc(e.get('timestamp_utc') or e['details']['timestamp']) for e in direct]

    # Pass 2a: Identify contextual completed/started backups linked to investigated network flows or target destination
    contextual_jobs = set()
    backup_window = timedelta(minutes=RULES.get('backup_job_window_minutes', 30))

    def _near_window(dt):
        if in_window(dt.isoformat()):
            return True
        return any(abs(dt - ref_t) <= backup_window for ref_t in direct_times)

    for e in classified:
        if e.get('_direct'):
            continue
        d = e['details']
        if e['source_type'] == 'file_activity' and d.get('operation') in ('backup_started', 'backup_completed'):
            host_cf = (d.get('hostname') or '').casefold()
            dest = (d.get('destination_ip') or '').strip()
            job_id = (d.get('job_id') or '').strip()
            dt = _parse_utc(e.get('timestamp_utc') or d['timestamp'])
            if host_cf not in relevant_hosts or not _near_window(dt):
                continue
            linked_flow = any(
                h == host_cf and (not dest or flow_dest == dest) and abs(dt - flow_t) <= backup_window
                for h, flow_dest, flow_t in direct_net_flows
            )
            linked_dest = bool(target_dest and dest == target_dest and in_window(dt.isoformat()))
            if linked_flow or linked_dest:
                if job_id:
                    contextual_jobs.add((host_cf, job_id))
                e['_ctx'] = (
                    f"Contextually relevant backup record ({d.get('operation')}, job {job_id or 'unnumbered'}) "
                    f"on affected host {d.get('hostname')} correlated with investigated transfer to {dest or target_dest}."
                )

    # Pass 2b: Propagate contextual job_id links (e.g. backup_started matching backup_completed's job_id) + session/host-account links
    for e in classified:
        if e.get('_direct') or e.get('_ctx'):
            continue
        d = e['details']
        host_cf = (d.get('hostname') or '').casefold()
        ts = e.get('timestamp_utc') or d.get('timestamp', '')
        dt = _parse_utc(ts)

        if e['source_type'] == 'file_activity' and d.get('operation') in ('backup_started', 'backup_completed'):
            job_id = (d.get('job_id') or '').strip()
            if job_id and (host_cf, job_id) in contextual_jobs and _near_window(dt):
                e['_ctx'] = f"Contextually relevant backup lifecycle record linked by job_id={job_id} on host {d.get('hostname')}."
                continue

        if d.get('session_id') and (host_cf, d.get('session_id')) in direct_sessions and _near_window(dt):
            e['_ctx'] = f"Contextually relevant via shared session_id={d.get('session_id')} on host {d.get('hostname')}."
            continue

        if e['source_type'] == 'network' and target_acc and not target_host:
            dest_ok = (not target_dest) or (d.get('destination_ip') == target_dest or d.get('source_ip') == target_dest)
            if host_cf in relevant_hosts and dest_ok and in_window(ts):
                e['_ctx'] = f"Contextually relevant network flow on host {d.get('hostname')} where account {target_acc} was active."
                continue

    for e in classified:
        if e.get('_direct'):
            pass
        elif e.get('_ctx'):
            e['relevance_level'] = 'contextually_relevant'
            e['in_scope'] = True
            e['relevance_explanation'] = e['_ctx']
        else:
            d = e['details']
            ts = e.get('timestamp_utc') or d.get('timestamp', '')
            e['relevance_level'] = 'background'
            e['in_scope'] = False
            if not in_window(ts):
                e['relevance_explanation'] = 'Outside configured investigation time window.'
            elif target_host and (d.get('hostname') or '').casefold() != target_host.casefold():
                e['relevance_explanation'] = f"Occurred on host {d.get('hostname') or 'unknown'} outside target host {target_host}."
            else:
                e['relevance_explanation'] = 'Background activity without established investigative link to scoped entities or transfers.'
        e.pop('_direct', None)
        e.pop('_ctx', None)

    return classified


def scoped_events(items, scope):
    """Backward-compatible wrapper returning directly and contextually relevant events."""
    return [e for e in classify_event_relevance(items, scope) if e['relevance_level'] != 'background']


def _compute_source_states(case, active_ev, all_ev, obs, relevant_events):
    """Compute independent multi-dimensional state attributes for every evidence category."""
    states = {}
    for source, conf in case['sources'].items():
        active_items = [e for e in active_ev if e['source_type'] == source]
        inactive_items = [e for e in all_ev if e['source_type'] == source and not e['is_active']]
        collected = bool(active_items)
        if not active_items:
            integrity = 'NONE'
        elif all(e['integrity_status'] == 'VERIFIED' for e in active_items):
            integrity = 'VERIFIED'
        else:
            integrity = next((e['integrity_status'] for e in active_items if e['integrity_status'] != 'VERIFIED'), 'MISSING')
        replacement_required = any(e['integrity_status'] != 'VERIFIED' for e in active_items)
        examined = any(e['integrity_status'] == 'VERIFIED' for e in active_items)
        outcome = obs.get(source)
        informative = outcome is not None and outcome != 'unknown'

        if replacement_required:
            exam_status = 'replacement_required'
        elif not collected:
            exam_status = 'not_collected'
        elif informative:
            exam_status = 'examined_informative'
        else:
            exam_status = 'examined_inconclusive'

        # Expected information gain applies ONLY when a category lacks an informative observation.
        # Replacement of a secondary invalid artifact while the category is already informative must NOT
        # treat the category as an unexamined independent information-gain candidate.
        if not conf['authorized']:
            eligible = False
        elif informative:
            eligible = False
        elif replacement_required and conf['available']:
            eligible = True
        elif not collected and conf['available']:
            eligible = True
        elif collected and not replacement_required and not informative and conf['available'] and conf.get('supplementary_available') and not conf.get('no_additional_evidence'):
            eligible = True
        else:
            eligible = False

        states[source] = {
            'source_type': source,
            'available': conf['available'],
            'authorized': conf['authorized'],
            'cost': conf['cost'],
            'no_additional_evidence': conf.get('no_additional_evidence', False),
            'supplementary_available': conf.get('supplementary_available', False),
            'collected': collected,
            'active_evidence_ids': [e['id'] for e in active_items],
            'active_display_ids': [e['display_id'] for e in active_items],
            'active_fingerprints': [e['sha256'] for e in active_items],
            'historical_invalid_count': sum(1 for e in inactive_items if e['integrity_status'] != 'VERIFIED'),
            'integrity_status': integrity,
            'examined': examined,
            'observation': outcome or 'none',
            'informative_observation': informative,
            'examination_status': exam_status,
            'supplementary_possible': bool(collected and not informative and not replacement_required and conf['available'] and not conf.get('no_additional_evidence')),
            'replacement_available': bool(replacement_required),
            'recommendation_eligible': eligible,
            'relevant_event_count': sum(1 for e in relevant_events if e['source_type'] == source),
        }
    return states


def _workspace_revision(case, active_ev, result):
    payload = {
        'case_id': case['id'],
        'name': case['name'],
        'description': case['description'],
        'investigator': case['case_metadata'].get('investigator', ''),
        'assessment_revision': result['assessment_revision'],
        'sources': case['sources'],
        'scope': case['case_metadata'].get('scope', {}),
        'cost_aware': case['case_metadata'].get('cost_aware', True),
        'severity': case['case_metadata'].get('severity', 'medium'),
        'review': case.get('review'),
        'response': case.get('response'),
        'evidence_active': [(e['id'], e['sha256'], e['integrity_status'], e['is_active']) for e in active_ev],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]


def assess(case_id, save=True, check_integrity=False):
    if check_integrity:
        verify_case(case_id, active_only=True)
    case = getcase(case_id)
    all_ev = _list_evidence_raw(case_id, include_inactive=True)
    active_ev = [e for e in all_ev if e['is_active']]

    all_events = events(case_id, valid_only=True, active_only=True)
    classified = classify_event_relevance(all_events, case['case_metadata'].get('scope', {}))
    relevant_events = [e for e in classified if e['relevance_level'] != 'background']

    findings = extract_findings(relevant_events)
    obs = {f['source_type']: f['outcome'] for f in findings}
    p = evaluate_hypotheses(obs)

    source_states = _compute_source_states(case, active_ev, all_ev, obs, relevant_events)
    rank_candidates = {
        s: {
            'available': st['recommendation_eligible'],
            'authorized': st['authorized'],
            'cost': st['cost'],
            'examined': not st['recommendation_eligible'],
        }
        for s, st in source_states.items()
    }
    ranks = rank_sources(p, rank_candidates, case['case_metadata'].get('cost_aware', True))
    for r in ranks:
        st = source_states[r['source_type']]
        if st['replacement_available']:
            r['recommendation_reason'] = 'Previous active artifact failed integrity verification; replacement or recovery is recommended.'
        elif st['supplementary_available']:
            r['recommendation_reason'] = 'Previously examined source was inconclusive; investigator indicated supplementary evidence may resolve ambiguity.'
        else:
            r['recommendation_reason'] = 'Unexamined source with positive expected uncertainty reduction.'
        r['source_state'] = st['examination_status']

    informative = sum(x != 'unknown' for x in obs.values())
    tied = [HYPOTHESES[i] for i, v in enumerate(p) if math.isclose(v, max(p), abs_tol=1e-9)]
    lead = tied[0] if informative and len(tied) == 1 else None
    invalid = any(e['integrity_status'] != 'VERIFIED' for e in active_ev)
    historical_invalid = any(not e['is_active'] and e['integrity_status'] != 'VERIFIED' for e in all_ev)

    matrix = []
    for source, outcome in obs.items():
        if outcome not in MODEL[source]:
            continue
        likelihood = MODEL[source][outcome]
        favored = [HYPOTHESES[i] for i, v in enumerate(likelihood) if math.isclose(v, max(likelihood), abs_tol=1e-9)]
        is_contra = bool(lead and max(likelihood) > RULES['contradiction_likelihood_ratio'] * likelihood[HYPOTHESES.index(lead)])
        matrix.append({
            'observation_id': f'{source}:{outcome}',
            'source': source,
            'outcome': outcome,
            'likelihoods': dict(zip(HYPOTHESES, likelihood)),
            'favored_hypothesis': favored[0] if len(favored) == 1 else None,
            'favored_hypotheses': favored,
            'contradiction': is_contra,
        })

    contradiction = any(m['contradiction'] for m in matrix)
    needs_corroboration = obs.get('network') == 'unexpected_network_transfer' and any(
        x['source_type'] == 'file_activity' and not source_states['file_activity']['collected'] for x in ranks
    )
    risk_checkpoint = any((x['potential_contradiction_risk'] or 0) >= RULES['contradiction_risk_threshold'] for x in ranks)
    base_sufficient = max(p) >= RULES['support_threshold'] and informative >= 2 and not invalid

    if not active_ev:
        status = 'NOT_STARTED'
    elif base_sufficient and (needs_corroboration or risk_checkpoint):
        status = 'PENDING_CORROBORATION'
    elif base_sufficient and contradiction:
        status = 'QUALIFIED_REVIEW_READY'
    elif base_sufficient:
        status = 'READY_FOR_REVIEW'
    elif ranks:
        status = 'ADDITIONAL_EVIDENCE_REQUIRED'
    else:
        status = 'INCONCLUSIVE'

    core_for_rev = {
        'observations': obs,
        'posterior': dict(zip(HYPOTHESES, p)),
        'status': status,
        'integrity_warning': invalid,
        'active_evidence': [(e['id'], e['sha256'], e['integrity_status']) for e in active_ev],
        'scope': case['case_metadata'].get('scope', {}),
        'model_config': CONFIG,
        'rules_config': RULES,
    }
    assessment_revision = hashlib.sha256(json.dumps(core_for_rev, sort_keys=True).encode()).hexdigest()[:16]

    result = {
        'assessment_revision': assessment_revision,
        'model_version': MODEL_VERSION,
        'calculation_steps': calculation_steps(obs),
        'observations': obs,
        'source_states': source_states,
        'checkpoint': {
            'potential_contradiction_risk': max(((r['potential_contradiction_risk'] or 0) for r in ranks), default=0) if lead else None,
            'file_corroboration_pending': needs_corroboration,
            'risk_threshold': RULES['contradiction_risk_threshold'],
        },
        'findings': findings,
        'leading_hypotheses': tied if informative else [],
        'out_of_scope_count': len(all_events) - len(relevant_events),
        'directly_relevant_count': sum(1 for e in classified if e['relevance_level'] == 'directly_relevant'),
        'contextually_relevant_count': sum(1 for e in classified if e['relevance_level'] == 'contextually_relevant'),
        'background_count': sum(1 for e in classified if e['relevance_level'] == 'background'),
        'posterior': dict(zip(HYPOTHESES, p)),
        'entropy_bits': entropy(p),
        'leading_hypothesis': lead,
        'status': status,
        'contradiction_present': contradiction,
        'recommendations': ranks,
        'matrix': matrix,
        'integrity_warning': invalid,
        'historical_integrity_disclosed': historical_invalid,
        'limitations': [
            'Illustrative, uncalibrated likelihoods; model support is not a probability of guilt.',
            'Conditional independence is assumed; backup corroboration can reuse network evidence.',
            'A matching hash establishes byte consistency after registration, not truth or lawful acquisition.',
        ],
    }

    sig_payload = {k: v for k, v in result.items() if k != 'recommendations'}
    sig = hashlib.sha256(json.dumps(sig_payload, sort_keys=True).encode()).hexdigest()
    if save:
        with connect() as c:
            last = c.execute('SELECT signature FROM investigation_results WHERE case_id=? ORDER BY rowid DESC LIMIT 1', (case_id,)).fetchone()
            if not last or last['signature'] != sig:
                c.execute('INSERT INTO investigation_results VALUES(?,?,?,?,?)', (uid(), case_id, sig, now(), json.dumps(result)))
    return result


def validate_scope(scope):
    if not isinstance(scope, dict):
        fail('Scope must be an object')
    allowed = {'target_hostname', 'account', 'destination_ip', 'start_time', 'end_time'}
    if any(k not in allowed for k in scope):
        fail('Unsupported scope field')
    result = {}
    for key, value in scope.items():
        if value is None or value == '':
            continue
        if not isinstance(value, str):
            fail(f'{key} must be text')
        value = value.strip()
        if key == 'destination_ip':
            try:
                value = str(ipaddress.ip_address(value))
            except ValueError:
                fail('Destination IP must be a valid IP address')
        if key in ('start_time', 'end_time'):
            try:
                dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
                if dt.tzinfo is None:
                    raise ValueError()
                value = dt.astimezone(timezone.utc).isoformat()
            except ValueError:
                fail(f'{key} must be an ISO 8601 timestamp with timezone')
        result[key] = value
    if result.get('start_time') and result.get('end_time') and result['start_time'] > result['end_time']:
        fail('Scope start time must precede end time')
    return result


class CaseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ''
    investigator: str = ''
    severity: str = 'medium'
    scope: dict = Field(default_factory=dict)


class CasePatch(BaseModel):
    name: str | None = None
    description: str | None = None
    investigator: str | None = None
    severity: str | None = None
    scope: dict | None = None
    cost_aware: bool | None = None


class DemoIn(BaseModel):
    scenario_id: str


class ReleaseIn(BaseModel):
    source_type: str
    acquisition_mode: str = 'manual'


class ContradictionDispositionIn(BaseModel):
    observation_id: str
    status: str
    related_evidence_ids: list[str] = Field(default_factory=list)
    explanation: str = ''
    investigator_notes: str = ''


class ReviewIn(BaseModel):
    conclusion: str
    notes: str = ''
    disagreement_justification: str = ''
    contradiction_acknowledgment: str = ''
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradiction_dispositions: list[ContradictionDispositionIn] = Field(default_factory=list)
    assessment_revision: str = Field(min_length=1)


class ResponseChecklistIn(BaseModel):
    index: int = Field(ge=0)
    status: str
    notes: str = ''


class ResponseIn(BaseModel):
    severity: str = 'medium'
    ongoing_harm: bool = False
    volatile_evidence_available: bool = False
    notes: str = Field(default='', max_length=4000)


def newcase(name, description='', scenario=None, sources=None, metadata=None):
    cid = uid()
    sources = _normalize_sources(sources or {s: {'available': True, 'authorized': True, 'cost': cost} for s, cost in COSTS.items()})
    with connect() as c:
        c.execute(
            'INSERT INTO cases(id,name,description,created_at,scenario,sources,review,response,case_metadata) VALUES(?,?,?,?,?,?,NULL,NULL,?)',
            (cid, name, description, now(), scenario, json.dumps(sources), json.dumps(metadata or {})),
        )
    return getcase(cid)


@app.get('/api/health')
def health():
    return {'status': 'ok', 'database': 'available', 'model_version': MODEL_VERSION}


@app.post('/api/cases', status_code=201)
def create_case(body: CaseIn):
    if body.severity not in ('low', 'medium', 'high'):
        fail('Invalid severity')
    return newcase(
        body.name,
        body.description,
        metadata={'investigator': body.investigator, 'severity': body.severity, 'scope': validate_scope(body.scope)},
    )


@app.get('/api/cases')
def list_cases():
    """Return stored case list without rehashing unrelated cases."""
    with connect() as c:
        ids = [x['id'] for x in c.execute('SELECT id FROM cases ORDER BY created_at DESC')]
    return [getcase(i) for i in ids]


@app.get('/api/cases/{cid}')
def case(cid: str):
    return getcase(cid)


@app.patch('/api/cases/{cid}')
def update_case(cid: str, body: CasePatch):
    cobj = getcase(cid)
    changes = body.model_dump(exclude_unset=True)
    meta = dict(cobj['case_metadata'])
    if changes.get('severity') is not None and changes['severity'] not in ('low', 'medium', 'high'):
        fail('Invalid severity')
    if changes.get('scope') is not None:
        changes['scope'] = validate_scope(changes['scope'])
    scope_changed = 'scope' in changes and changes['scope'] != meta.get('scope', {})
    cost_aware_changed = 'cost_aware' in changes and changes['cost_aware'] != meta.get('cost_aware', True)
    severity_changed = 'severity' in changes and changes['severity'] != meta.get('severity', 'medium')
    for field in ('investigator', 'severity', 'scope', 'cost_aware'):
        if field in changes and changes[field] is not None:
            meta[field] = changes[field]
    with connect() as c:
        c.execute(
            'UPDATE cases SET name=?,description=?,case_metadata=? WHERE id=?',
            (
                changes.get('name') or cobj['name'],
                changes.get('description') if changes.get('description') is not None else cobj['description'],
                json.dumps(meta),
                cid,
            ),
        )
        if scope_changed:
            mark_stale(c, cid, 'Case scope changed')
        elif severity_changed or cost_aware_changed:
            # Ranking-only or severity changes keep valid reviews fresh; severity invalidates response only
            if severity_changed:
                row = c.execute('SELECT response FROM cases WHERE id=?', (cid,)).fetchone()
                if row and row['response']:
                    resp = json.loads(row['response'])
                    resp.update({'fresh': False, 'stale_reason': 'Case severity changed'})
                    c.execute('UPDATE cases SET response=? WHERE id=?', (json.dumps(resp), cid))
    assess(cid, save=True, check_integrity=False)
    return getcase(cid)


def _timeline_rows(cid):
    rows = events(cid, valid_only=False, active_only=True)
    scope = getcase(cid)['case_metadata'].get('scope', {})
    return classify_event_relevance(rows, scope)


@app.get('/api/cases/{cid}/workspace')
def workspace(cid: str):
    """Consolidated single-snapshot endpoint using bounded consistency check without mutating verification timestamps."""
    consistent = False
    for _ in range(2):
        cobj = getcase(cid)
        ev = _list_evidence_raw(cid, include_inactive=True)
        active_ev = [e for e in ev if e['is_active']]
        result = assess(cid, save=False, check_integrity=False)
        tl = _timeline_rows(cid)
        hist = investigation_history(cid)
        rev1 = _workspace_revision(cobj, active_ev, result)
        # Re-verify case metadata & active evidence state did not change mid-assembly
        cobj_check = getcase(cid)
        ev_check = [e for e in _list_evidence_raw(cid, include_inactive=True) if e['is_active']]
        if (
            cobj_check['case_metadata'] == cobj['case_metadata']
            and cobj_check['sources'] == cobj['sources']
            and cobj_check['review'] == cobj['review']
            and cobj_check['response'] == cobj['response']
            and [(e['id'], e['sha256'], e['integrity_status']) for e in ev_check]
            == [(e['id'], e['sha256'], e['integrity_status']) for e in active_ev]
        ):
            consistent = True
            break
    if not consistent:
        fail(
            'Case state changed concurrently while assembling the workspace snapshot. Retry loading the workspace.',
            status=409,
            code='WORKSPACE_SNAPSHOT_CONFLICT',
        )
    return {
        'case': cobj,
        'case_ref': _case_display_ref(cobj),
        'evidence': ev,
        'evidence_count': len(active_ev),
        'event_count': sum(1 for e in tl if e['valid']),
        'timeline': tl,
        'investigation': result,
        'source_states': result['source_states'],
        'history': hist,
        'review': cobj['review'],
        'response': cobj['response'],
        'workspace_revision': rev1,
        'assessment_revision': result['assessment_revision'],
        'integrity_summary': {
            'active_total': len(active_ev),
            'active_verified': sum(1 for e in active_ev if e['integrity_status'] == 'VERIFIED'),
            'active_failed': sum(1 for e in active_ev if e['integrity_status'] != 'VERIFIED'),
            'historical_superseded': sum(1 for e in ev if not e['is_active']),
        },
    }


@app.get('/api/cases/{cid}/summary')
def summary(cid: str):
    result = assess(cid, save=False, check_integrity=False)
    active_ev = _list_evidence_raw(cid, include_inactive=False)
    tl = _timeline_rows(cid)
    return {
        'case': getcase(cid),
        'evidence_count': len(active_ev),
        'event_count': sum(1 for e in tl if e['valid']),
        'investigation': result,
    }


@app.get('/api/cases/{cid}/evidence')
def list_evidence(cid: str, include_inactive: bool = True):
    return _list_evidence_raw(cid, include_inactive=include_inactive)


@app.post('/api/cases/{cid}/evidence')
async def add_evidence(
    cid: str,
    file: UploadFile = File(...),
    source_type: str = Form(...),
    source_description: str = Form(...),
    collector: str = Form(...),
    acquisition_method: str = Form(...),
    acquired_at: str = Form(...),
    authorized: bool = Form(...),
    synthetic: bool = Form(False),
    provenance_notes: str = Form(''),
    confirm_source_available: bool = Form(False),
    replace_evidence_id: str | None = Form(None),
    acquisition_origin: str = Form('manual'),
):
    if not authorized:
        fail('Collection must be authorized')
    if not all([source_description.strip(), collector.strip(), acquisition_method.strip(), acquired_at.strip()]):
        fail('Complete acquisition metadata is required')
    try:
        stamp = datetime.fromisoformat(acquired_at.replace('Z', '+00:00'))
        if not stamp.tzinfo:
            raise ValueError()
    except ValueError:
        fail('Acquisition timestamp requires a timezone')
    data = await file.read(MAX + 1)
    result = upload(
        cid,
        source_type,
        file.filename or '',
        data,
        {
            'source_description': source_description,
            'collector': collector,
            'acquisition_method': acquisition_method,
            'acquired_at': acquired_at,
            'authorized': authorized,
            'synthetic': synthetic,
            'provenance_notes': provenance_notes,
        },
        confirm_source_available=confirm_source_available,
        replace_evidence_id=replace_evidence_id,
        recovery_method=acquisition_method if replace_evidence_id else '',
        acquisition_origin=acquisition_origin,
    )
    assess(cid, save=True, check_integrity=False)
    return result


@app.post('/api/evidence/{eid}/recover')
async def recover_evidence_endpoint(
    eid: str,
    file: UploadFile = File(...),
    collector: str = Form(...),
    recovery_method: str = Form(...),
    acquired_at: str = Form(...),
    provenance_notes: str = Form(''),
    source_description: str = Form(''),
    confirm_source_available: bool = Form(False),
):
    try:
        stamp = datetime.fromisoformat(acquired_at.replace('Z', '+00:00'))
        if not stamp.tzinfo:
            raise ValueError()
    except ValueError:
        fail('Acquisition timestamp requires a timezone')
    data = await file.read(MAX + 1)
    return recover_evidence(
        eid=eid,
        case_id=None,
        filename=file.filename or '',
        data=data,
        collector=collector,
        recovery_method=recovery_method,
        acquired_at=acquired_at,
        provenance_notes=provenance_notes,
        source_description=source_description,
        confirm_source_available=confirm_source_available,
    )


@app.get('/api/evidence/{eid}')
def evidence(eid: str):
    """Read stored evidence metadata without mutating verification timestamps."""
    e = getev(eid)
    all_ev = _list_evidence_raw(e['case_id'], include_inactive=True)
    return next(x for x in all_ev if x['id'] == eid)


@app.post('/api/evidence/{eid}/verify')
def verify_endpoint(eid: str):
    status = verify(eid, record=True)
    result = assess(getev(eid)['case_id'], save=True, check_integrity=False)
    return {'integrity_status': status, 'investigation': result}


@app.post('/api/cases/{cid}/verify')
def verify_case_endpoint(cid: str):
    changed = verify_case(cid, active_only=True)
    result = assess(cid, save=True, check_integrity=False)
    return {'integrity_changed': changed, 'evidence': _list_evidence_raw(cid), 'investigation': result}


@app.get('/api/evidence/{eid}/custody')
def history_custody(eid: str):
    getev(eid)
    with connect() as c:
        return [dict(r) for r in c.execute('SELECT * FROM custody_history WHERE evidence_id=? ORDER BY rowid', (eid,))]


@app.get('/api/evidence/{eid}/events')
def evidence_events(eid: str):
    e = getev(eid)
    rows = events(e['case_id'], valid_only=False, active_only=False)
    return [x for x in rows if any(ref['evidence_id'] == eid for ref in x['source_references'])]


@app.get('/api/cases/{cid}/timeline')
def timeline(cid: str):
    return _timeline_rows(cid)


@app.get('/api/cases/{cid}/graph')
def graph(cid: str, include_background: bool = False):
    """Entity-centered source-backed graph preserving explicit observed vs inferred relationships."""
    case = getcase(cid)
    all_ev = _list_evidence_raw(cid, include_inactive=False)
    inventory = {e['id']: e for e in all_ev}
    tl = _timeline_rows(cid)
    es = [e for e in tl if e['valid'] and (include_background or e.get('relevance_level') != 'background')]

    nodes = {}
    edges = []
    seen_edges = set()

    def add_node(nid, **kwargs):
        if nid not in nodes:
            nodes[nid] = {'id': nid, **kwargs}
        else:
            for k, v in kwargs.items():
                if v is not None and not nodes[nid].get(k):
                    nodes[nid][k] = v

    def add_edge(eid_key, source, target, rel_label, relationship_type, ev_ids, event_ids, raw_refs=None):
        if eid_key in seen_edges:
            return
        seen_edges.add(eid_key)
        edges.append({
            'id': eid_key,
            'source': source,
            'target': target,
            'label': rel_label,
            'relationship_type': relationship_type,
            'evidence_ids': sorted(set(ev_ids)),
            'event_ids': list(dict.fromkeys(event_ids)),
            'source_references': raw_refs or [],
        })

    for e in es:
        eid = e['id']
        d = e['details']
        refs = [r for r in e.get('source_references', []) if r.get('valid')]
        ev_ids = [r['evidence_id'] for r in refs]
        if not ev_ids:
            continue
        rel_level = e.get('relevance_level', 'directly_relevant')

        # Event node (collapsible/toggleable in frontend, always available for provenance)
        add_node(
            eid,
            label=d.get('event_id', eid),
            kind='event',
            source_type=e['source_type'],
            timestamp_utc=e['timestamp_utc'],
            description=e.get('description'),
            relevance_level=rel_level,
        )

        host = d.get('hostname')
        user = d.get('username')
        src_ip = d.get('source_ip')
        dest_ip = d.get('destination_ip')
        fname = d.get('file_name')
        sess = d.get('session_id')
        job = d.get('job_id')

        host_id = f'hostname::{host}' if host else None
        user_id = f'username::{user}' if user else None
        src_ip_id = f'source_ip::{src_ip}' if src_ip else None
        dest_ip_id = f'destination_ip::{dest_ip}' if dest_ip else None
        file_id = f'file_name:{host or ""}:{fname}' if fname else None
        sess_id = f'session_id:{host or ""}:{sess}' if sess else None
        job_id_node = f'job_id:{host or ""}:{job}' if job else None

        if host_id:
            add_node(host_id, label=host, kind='hostname', relevance_level=rel_level)
            add_edge(f'{eid}:{host_id}', eid, host_id, 'recorded hostname', 'observed', ev_ids, [eid], refs)
        if user_id:
            add_node(user_id, label=user, kind='username', relevance_level=rel_level)
            add_edge(f'{eid}:{user_id}', eid, user_id, 'recorded username', 'observed', ev_ids, [eid], refs)
        if src_ip_id:
            add_node(src_ip_id, label=src_ip, kind='source_ip', relevance_level=rel_level)
            add_edge(f'{eid}:{src_ip_id}', eid, src_ip_id, 'recorded source_ip', 'observed', ev_ids, [eid], refs)
        if dest_ip_id:
            add_node(dest_ip_id, label=dest_ip, kind='destination_ip', relevance_level=rel_level)
            add_edge(f'{eid}:{dest_ip_id}', eid, dest_ip_id, 'recorded destination_ip', 'observed', ev_ids, [eid], refs)
        if file_id:
            add_node(file_id, label=fname, kind='file_name', hostname=host or None, relevance_level=rel_level)
            add_edge(f'{eid}:{file_id}', eid, file_id, 'recorded file_name', 'observed', ev_ids, [eid], refs)
        if sess_id:
            add_node(sess_id, label=sess, kind='session_id', hostname=host or None, relevance_level=rel_level)
            add_edge(f'{eid}:{sess_id}', eid, sess_id, 'recorded session_id', 'observed', ev_ids, [eid], refs)
        if job_id_node:
            add_node(job_id_node, label=job, kind='job_id', hostname=host or None, relevance_level=rel_level)
            add_edge(f'{eid}:{job_id_node}', eid, job_id_node, 'recorded job_id', 'observed', ev_ids, [eid], refs)

        # Typed entity-to-entity relationships strictly backed by the same source record
        if e['source_type'] == 'authentication':
            if user_id and host_id:
                rel = 'AUTHENTICATED_ON' if d.get('status') == 'success' else 'ATTEMPTED_LOGIN_ON'
                add_edge(f'rel:{rel}:{user_id}:{host_id}:{eid}', user_id, host_id, rel, 'observed', ev_ids, [eid], refs)
                if d.get('status') == 'success':
                    add_edge(f'inferred:{eid}', user_id, host_id, 'account associated with host', 'inferred_association', ev_ids, [eid], refs)
            if src_ip_id and host_id:
                add_edge(f'rel:CONNECTED_FROM:{src_ip_id}:{host_id}:{eid}', src_ip_id, host_id, 'CONNECTED_TO', 'observed', ev_ids, [eid], refs)
            if user_id and sess_id:
                add_edge(f'rel:SESSION:{user_id}:{sess_id}:{eid}', user_id, sess_id, 'ASSOCIATED_WITH_SESSION', 'observed', ev_ids, [eid], refs)
        elif e['source_type'] == 'file_activity':
            if d.get('operation') in ('backup_started', 'backup_completed') and job_id_node:
                if user_id:
                    add_edge(f'rel:EXEC_BACKUP:{user_id}:{job_id_node}:{eid}', user_id, job_id_node, 'EXECUTED_BACKUP', 'observed', ev_ids, [eid], refs)
                if file_id:
                    add_edge(f'rel:BACKUP_FILE:{job_id_node}:{file_id}:{eid}', job_id_node, file_id, 'ACCESSED_FILE', 'observed', ev_ids, [eid], refs)
                if dest_ip_id:
                    add_edge(f'rel:BACKUP_DEST:{job_id_node}:{dest_ip_id}:{eid}', job_id_node, dest_ip_id, 'CONNECTED_TO', 'observed', ev_ids, [eid], refs)
            elif user_id and file_id:
                add_edge(f'rel:ACCESSED:{user_id}:{file_id}:{eid}', user_id, file_id, 'ACCESSED_FILE', 'observed', ev_ids, [eid], refs)
                if host_id:
                    add_edge(f'rel:FILE_HOST:{file_id}:{host_id}:{eid}', file_id, host_id, 'HOSTED_ON', 'observed', ev_ids, [eid], refs)
            if user_id and sess_id:
                add_edge(f'rel:FILE_SESS:{user_id}:{sess_id}:{eid}', user_id, sess_id, 'ASSOCIATED_WITH_SESSION', 'observed', ev_ids, [eid], refs)
        elif e['source_type'] == 'network':
            if host_id and dest_ip_id and d.get('direction') == 'outbound':
                add_edge(f'rel:NET_OUT:{host_id}:{dest_ip_id}:{eid}', host_id, dest_ip_id, 'CONNECTED_TO', 'observed', ev_ids, [eid], refs)
            elif src_ip_id and host_id and d.get('direction') == 'inbound':
                add_edge(f'rel:NET_IN:{src_ip_id}:{host_id}:{eid}', src_ip_id, host_id, 'CONNECTED_TO', 'observed', ev_ids, [eid], refs)

        for ref in refs:
            item = inventory.get(ref['evidence_id'])
            if item and item['integrity_status'] == 'VERIFIED':
                ev_node_id = 'evidence:' + item['id']
                add_node(
                    ev_node_id,
                    label=f"{item['display_id']} · {item['original_filename']}",
                    kind='evidence',
                    evidence_id=item['id'],
                    display_id=item['display_id'],
                )
                add_edge(f'{eid}:{ev_node_id}', eid, ev_node_id, 'source evidence', 'observed', [item['id']], [eid], [ref])

    return {'nodes': list(nodes.values()), 'edges': edges, 'note': 'Recorded associations are source-backed and do not establish causation.'}


@app.post('/api/cases/{cid}/investigate')
def investigate(cid: str):
    return assess(cid, save=True, check_integrity=True)


@app.get('/api/cases/{cid}/investigation')
def current_investigation(cid: str):
    return assess(cid, save=False, check_integrity=False)


@app.get('/api/cases/{cid}/history')
def investigation_history(cid: str):
    getcase(cid)
    with connect() as c:
        return [{'timestamp': r['timestamp'], 'result': json.loads(r['result'])} for r in c.execute('SELECT * FROM investigation_results WHERE case_id=? ORDER BY rowid', (cid,))]


@app.patch('/api/cases/{cid}/sources')
def source_settings(cid: str, body: dict):
    cobj = getcase(cid)
    old_sources = json.loads(json.dumps(cobj['sources']))
    sources = cobj['sources']
    before_assess = assess(cid, save=False, check_integrity=False)

    for key, value in body.items():
        if key not in sources or not isinstance(value, dict):
            fail('Invalid source')
        for field in ('available', 'authorized', 'cost', 'no_additional_evidence', 'supplementary_available'):
            if field in value:
                sources[key][field] = value[field]
        if (
            not isinstance(sources[key].get('available'), bool)
            or not isinstance(sources[key].get('authorized'), bool)
            or not isinstance(sources[key].get('no_additional_evidence'), bool)
            or not isinstance(sources[key].get('supplementary_available'), bool)
            or not isinstance(sources[key].get('cost'), (float, int))
            or not 0 <= sources[key]['cost'] <= 10000
        ):
            fail('Invalid source configuration')

    # Determine whether changes affect forensic sufficiency/corroboration/authorization vs ranking cost only
    auth_changed = any(sources[s]['authorized'] != old_sources[s]['authorized'] for s in sources)
    avail_changed = any(sources[s]['available'] != old_sources[s]['available'] for s in sources)

    with connect() as c:
        c.execute('UPDATE cases SET sources=? WHERE id=?', (json.dumps(sources), cid))

    after_assess = assess(cid, save=True, check_integrity=False)
    material_assessment_change = (
        after_assess['assessment_revision'] != before_assess['assessment_revision']
        or after_assess['status'] != before_assess['status']
        or after_assess['checkpoint'].get('file_corroboration_pending') != before_assess['checkpoint'].get('file_corroboration_pending')
    )
    # Only invalidate saved review when authorization changed or assessment sufficiency/status materially changed
    if auth_changed or material_assessment_change or (avail_changed and before_assess['status'] in ('INCONCLUSIVE', 'ADDITIONAL_EVIDENCE_REQUIRED', 'PENDING_CORROBORATION')):
        with connect() as c:
            mark_stale(c, cid, 'Material source availability or authorization settings changed')
    return after_assess


VALID_CONTRADICTION_STATUSES = (
    'detected',
    'under_review',
    'unresolved',
    'reviewed_unresolved',
    'explained_with_supporting_evidence',
)


def validate_contradiction_resolution(matched_contradiction, conclusion, disp, findings, valid_ids, active_ev_by_id):
    """Validate that evidence cited to explain a contradiction specifically explains that contradiction under the supported conclusion."""
    obs_id = matched_contradiction['observation_id']
    c_source = matched_contradiction['source']
    c_outcome = matched_contradiction['outcome']

    if not disp.explanation.strip():
        fail(f'Explained contradiction {obs_id} requires a non-empty explanation')
    if not disp.related_evidence_ids:
        fail(f'Explained contradiction {obs_id} requires relevant verified supporting evidence')
    if not set(disp.related_evidence_ids) <= valid_ids:
        fail(f'Disposition for {obs_id} references invalid, inactive, or foreign evidence')

    observed_findings = [f for f in findings if f.get('status') == 'observed' and f.get('outcome') != 'unknown']
    by_source = {f['source_type']: f for f in observed_findings}
    cited_set = set(disp.related_evidence_ids)

    # Specific rule: unexpected network transfer explained as authorized_backup requires corroborated backup finding (FILE-001)
    if c_source == 'network' and c_outcome == 'unexpected_network_transfer' and conclusion == 'authorized_backup':
        file_f = by_source.get('file_activity')
        if not file_f or file_f.get('outcome') != 'corroborated_backup_execution':
            fail(
                f'Explaining {obs_id} as an authorized backup requires a valid corroborated backup execution finding (FILE-001).'
            )
        backup_ev_ids = set(file_f.get('evidence_ids', []))
        backup_file_ev_ids = {eid for eid in backup_ev_ids if active_ev_by_id.get(eid, {}).get('source_type') == 'file_activity'}
        if not cited_set <= backup_ev_ids:
            fail(
                f'Supporting evidence for {obs_id} must reference the corroborated backup finding (FILE-001) rather than unrelated sources such as authentication alone.'
            )
        if not (cited_set & backup_file_ev_ids):
            fail(
                f'Explaining {obs_id} as an authorized backup requires citing the corroborated backup execution file-activity evidence.'
            )
        return

    # General rule for other contradictions: cited evidence must come from observed findings favoring the supported conclusion
    if conclusion not in HYPOTHESES:
        return
    h_idx = HYPOTHESES.index(conclusion)
    favoring_findings = [
        f for f in observed_findings
        if f['source_type'] != c_source
        and f['outcome'] in MODEL.get(f['source_type'], {})
        and math.isclose(MODEL[f['source_type']][f['outcome']][h_idx], max(MODEL[f['source_type']][f['outcome']]), abs_tol=1e-9)
    ]
    allowed_ids = {eid for f in favoring_findings for eid in f.get('evidence_ids', [])}
    contra_ids = set(by_source.get(c_source, {}).get('evidence_ids', []))
    if not favoring_findings or not (cited_set & allowed_ids):
        fail(
            f'Explaining contradiction {obs_id} under {conclusion} requires valid observed evidence from findings that actually support {conclusion}.'
        )
    if not cited_set <= (allowed_ids | contra_ids):
        fail(f'Evidence referenced for {obs_id} includes artifacts not linked to relevant explanatory findings.')


@app.post('/api/cases/{cid}/review')
def review(cid: str, body: ReviewIn):
    if body.conclusion not in (*HYPOTHESES, 'inconclusive'):
        fail('Unsupported conclusion')
    if not body.notes.strip():
        fail('Review notes are required')

    result = assess(cid, save=True, check_integrity=True)
    case = getcase(cid)

    if body.assessment_revision != result['assessment_revision']:
        fail(
            f"Assessment revision {body.assessment_revision} is outdated (current: {result['assessment_revision']}). Refresh the investigation before submitting review.",
            status=409,
            code='STALE_ASSESSMENT_REVISION',
        )

    active_ev = _list_evidence_raw(cid, include_inactive=False)
    active_ev_by_id = {e['id']: e for e in active_ev}
    valid_ids = {e['id'] for e in active_ev if e['integrity_status'] == 'VERIFIED'}
    if not set(body.supporting_evidence_ids) <= valid_ids:
        fail('Supporting evidence must belong to this case, be active, and pass integrity verification')

    relevant_ids = {eid for finding in result['findings'] for eid in finding['evidence_ids']}
    if body.supporting_evidence_ids and not set(body.supporting_evidence_ids) <= relevant_ids:
        fail('Supporting evidence must be relevant to the current case scope')

    selected_support = result['posterior'].get(body.conclusion) if body.conclusion in HYPOTHESES else None
    threshold = RULES['support_threshold']
    model_lead = result['leading_hypothesis']
    model_lead_support = result['posterior'].get(model_lead) if model_lead else max(result['posterior'].values())
    model_supported = bool(
        body.conclusion != 'inconclusive'
        and body.conclusion == model_lead
        and selected_support is not None
        and selected_support >= threshold
        and result['status'] in ('READY_FOR_REVIEW', 'QUALIFIED_REVIEW_READY')
    )
    disagree = body.conclusion != 'inconclusive' and not model_supported
    if disagree:
        just = body.disagreement_justification.strip()
        if not just:
            fail('Explain any disagreement with the model')
        if len(just) < 15 or len(just.split()) < 3:
            fail('Manual disagreement justification must explain the alternative interpretation (at least 3 words / 15 characters)')
        observed_relevant_ids = {
            eid
            for f in result['findings']
            if f.get('status') == 'observed'
            for eid in f.get('evidence_ids', [])
        }
        if observed_relevant_ids and not (set(body.supporting_evidence_ids) & observed_relevant_ids):
            fail('Manual investigator disagreement must reference relevant verified evidence from an observed finding')

    active_contradictions = [m for m in result['matrix'] if m['contradiction']]
    contradiction_by_obs = {m['observation_id']: m for m in active_contradictions}
    contradiction_by_src = {m['source']: m for m in active_contradictions}

    if body.contradiction_acknowledgment and not active_contradictions:
        fail('No current contradiction exists to acknowledge')

    # Validate structured contradiction dispositions
    disp_records = []
    submitted_obs_ids = set()
    for disp in body.contradiction_dispositions:
        if disp.status not in VALID_CONTRADICTION_STATUSES:
            fail(f'Unsupported contradiction disposition status: {disp.status}')
        matched = contradiction_by_obs.get(disp.observation_id) or contradiction_by_src.get(disp.observation_id)
        if not matched:
            fail(f'Contradiction disposition references unknown or inactive observation: {disp.observation_id}')
        obs_id = matched['observation_id']
        if obs_id in submitted_obs_ids:
            fail(f'Duplicate contradiction disposition for {obs_id}')
        submitted_obs_ids.add(obs_id)

        if not set(disp.related_evidence_ids) <= valid_ids:
            fail(f'Disposition for {obs_id} references invalid, inactive, or foreign evidence')
        if disp.related_evidence_ids and not set(disp.related_evidence_ids) <= relevant_ids:
            fail(f'Evidence referenced for contradiction {obs_id} must be relevant to the current investigation scope')
        if disp.status == 'explained_with_supporting_evidence':
            validate_contradiction_resolution(matched, body.conclusion, disp, result['findings'], valid_ids, active_ev_by_id)

        disp_records.append({
            'observation_id': obs_id,
            'source': matched['source'],
            'outcome': matched['outcome'],
            'status': disp.status,
            'related_evidence_ids': disp.related_evidence_ids,
            'explanation': disp.explanation.strip(),
            'investigator_notes': disp.investigator_notes.strip(),
            'reviewed_at': now(),
            'assessment_revision': result['assessment_revision'],
            'fresh': True,
        })

    # Ensure every detected contradiction has at least a tracked disposition record
    for m in active_contradictions:
        if m['observation_id'] not in submitted_obs_ids:
            disp_records.append({
                'observation_id': m['observation_id'],
                'source': m['source'],
                'outcome': m['outcome'],
                'status': 'detected',
                'related_evidence_ids': [],
                'explanation': '',
                'investigator_notes': body.contradiction_acknowledgment.strip() if body.contradiction_acknowledgment else '',
                'reviewed_at': now(),
                'assessment_revision': result['assessment_revision'],
                'fresh': True,
            })

    if body.conclusion != 'inconclusive':
        if result['status'] not in ('READY_FOR_REVIEW', 'QUALIFIED_REVIEW_READY'):
            fail('A supported conclusion requires sufficient reviewed evidence; record an inconclusive review instead')
        if not body.supporting_evidence_ids:
            fail('A supported conclusion requires a verified evidence reference')
        if active_contradictions:
            unresolved = [d['observation_id'] for d in disp_records if d['status'] != 'explained_with_supporting_evidence']
            if unresolved:
                fail(
                    f"Supported conclusion requires resolving all active contradictions with supporting evidence and explanation (pending/unresolved: {', '.join(unresolved)}). Record an inconclusive review or resolve each contradiction."
                )

    if body.conclusion == 'inconclusive':
        conclusion_basis = 'inconclusive'
        interpretation_limitations = 'Recorded as inconclusive pending stronger corroboration or resolved contradictions.'
    elif model_supported:
        conclusion_basis = 'model_supported'
        interpretation_limitations = 'Illustrative Bayesian support only; model support is not legal proof or proof of intent.'
    else:
        conclusion_basis = 'manual_investigator_interpretation'
        lead_text = (model_lead or 'no single leader').replace('_', ' ')
        interpretation_limitations = (
            f"Manual investigator interpretation ({body.conclusion.replace('_', ' ')} has "
            f"{(selected_support or 0) * 100:.2f}% model support, below the {threshold * 100:.0f}% threshold; "
            f"leading model hypothesis is {lead_text} at {(model_lead_support or 0) * 100:.2f}%). "
            "Model posterior probabilities remain unchanged; this manual conclusion is not model-supported."
        )

    record = {
        'conclusion': body.conclusion,
        'conclusion_basis': conclusion_basis,
        'model_supported': model_supported,
        'investigator_disagreement': conclusion_basis == 'manual_investigator_interpretation',
        'selected_hypothesis_support': selected_support,
        'support_threshold': threshold,
        'model_leading_hypothesis': model_lead,
        'model_leading_support': model_lead_support,
        'interpretation_limitations': interpretation_limitations,
        'notes': body.notes,
        'disagreement_justification': body.disagreement_justification,
        'contradiction_acknowledgment': body.contradiction_acknowledgment,
        'supporting_evidence_ids': body.supporting_evidence_ids,
        'contradiction_dispositions': disp_records,
        'assessment_revision': result['assessment_revision'],
        'timestamp': now(),
        'assessment': result,
        'fresh': True,
    }
    meta = dict(case['case_metadata'])
    history = meta.get('review_history', [])
    if case['review']:
        history.append(case['review'])
    meta['review_history'] = history
    with connect() as c:
        c.execute('UPDATE cases SET review=?,case_metadata=? WHERE id=?', (json.dumps(record), json.dumps(meta), cid))
    return getcase(cid)['review']


@app.post('/api/cases/{cid}/response')
def response(cid: str, body: ResponseIn):
    if body.severity not in ('low', 'medium', 'high'):
        fail('Invalid severity')
    result = assess(cid, save=True, check_integrity=True)
    case = getcase(cid)

    priority = (
        'Urgent containment'
        if body.ongoing_harm
        else 'Expedited response review'
        if body.severity == 'high'
        else 'Evidence preservation'
        if body.volatile_evidence_available
        else 'Further investigation'
    )

    lead = result['leading_hypothesis']
    review_ready = result['status'] in ('READY_FOR_REVIEW', 'QUALIFIED_REVIEW_READY')
    evidence_ids = sorted({eid for f in result['findings'] for eid in f['evidence_ids']})
    finding_refs = [f"{f['finding_id']} ({f['rule_id']})" for f in result['findings'] if f['status'] == 'observed']
    related_finding_summary = ', '.join(finding_refs) or 'No informative source findings'

    if body.ongoing_harm:
        immediate_action = 'Execute essential authorized containment immediately to stop ongoing harm without delaying for extended verification.'
        immediate_reason = 'Ongoing harmful activity takes strict precedence over hypothesis-specific containment delays.'
        preservation_action = (
            'Preserve accessible volatile memory/network state and verify SHA-256 hashes in parallel where safe, without delaying essential containment.'
            if body.volatile_evidence_available
            else 'Capture accessible logs and verify SHA-256 hashes in parallel where safe, without delaying essential containment.'
        )
        preservation_reason = (
            'Volatile state may be lost during emergency containment; capture safely in parallel without obstructing urgent mitigation.'
            if body.volatile_evidence_available
            else 'Parallel hash verification preserves evidentiary integrity while urgent containment proceeds.'
        )
        if lead == 'authorized_backup' and review_ready:
            containment_action = 'Apply essential authorized containment immediately without delaying for backup verification; review backup job authorization concurrently.'
            containment_reason = 'Ongoing harm overrides standard backup-verification containment holds; execute essential containment first.'
            further_action = 'Perform backup authorization and schedule verification with the operations owner in parallel without delaying containment.'
        elif review_ready and lead == 'account_compromise':
            containment_action = 'Execute authorized session revocation, token invalidation, and credential reset immediately to stop active unauthorized access.'
            containment_reason = 'Ongoing harm alongside compromise indicators requires immediate authorized containment.'
            further_action = 'Preserve authentication and network session logs in parallel and trace source IPs across hosts.'
        elif review_ready and lead == 'insider_misuse':
            containment_action = 'Apply immediate authorized access restriction on the affected account/resources to halt ongoing unauthorized activity.'
            containment_reason = 'Ongoing harm requires immediate authorized restriction while maintaining objective audit records.'
            further_action = 'Preserve file-activity logs and access baselines in parallel for formal security and HR/legal review.'
        else:
            containment_action = 'Apply immediate authorized host or session isolation to stop ongoing harm while preserving accessible evidence in parallel.'
            containment_reason = 'Ongoing harm requires immediate essential containment even when forensic attribution remains inconclusive.'
            further_action = 'Preserve accessible authentication, file, and network artifacts concurrently and resolve remaining gaps after containment.'
        eradication_action = 'Once essential containment halts active harm and root cause is reviewed, document authorized remediation steps cleanly.'
        eradication_reason = 'Separates urgent harm-stopping containment from post-incident configuration changes.'
        recovery_action = 'Verify containment effectiveness, restore authorized operations carefully, and archive the reviewed forensic report.'
        recovery_reason = 'Confirms safe recovery after emergency containment while retaining complete audit documentation.'
    else:
        immediate_action = 'Assess incident urgency and obtain authorization before executing containment changes.'
        immediate_reason = 'No ongoing harm was flagged; containment should remain proportionate and authorized.'
        preservation_action = (
            'Preserve volatile memory/network state and verify SHA-256 hashes of acquired logs.'
            if body.volatile_evidence_available
            else 'Verify integrity of collected artifacts and maintain documented custody records.'
        )
        preservation_reason = (
            'Volatile artifacts can be lost on reboot or session expiry.'
            if body.volatile_evidence_available
            else 'Integrity verification ensures observed findings remain reproducible.'
        )
        if lead == 'authorized_backup' and review_ready:
            containment_action = 'Verify backup authorization and job scope before taking disruptive host or account containment.'
            containment_reason = 'Current findings favor an authorized backup with no ongoing harm; disproportionate containment could disrupt legitimate operations.'
            further_action = 'Confirm authorization reference with operations owner and verify destination/volume match the approved schedule.'
        elif review_ready and lead == 'account_compromise':
            containment_action = 'Plan authorized session revocation and credential reset for the affected account while preserving authentication logs.'
            containment_reason = 'Findings favor account compromise; proportionate access controls reduce risk of continued unauthorized activity.'
            further_action = 'Preserve authentication and session records; inspect source IPs and pivot indicators across hosts.'
        elif review_ready and lead == 'insider_misuse':
            containment_action = 'Coordinate proportionate access review with authorized security and HR/legal stakeholders; avoid unsupported accusations.'
            containment_reason = 'Findings suggest unusual sensitive file access under known credentials requiring formal human review.'
            further_action = 'Preserve file-activity logs, access baselines, and corroborating host artifacts.'
        else:
            containment_action = 'Avoid disruptive account or host actions until inconclusive or contradictory findings are resolved, unless ongoing harm requires immediate intervention.'
            containment_reason = 'Current investigation remains inconclusive or pending corroboration.'
            further_action = 'Acquire missing or unexamined evidence and review contradictory findings before drawing attribution.'
        eradication_action = 'After authorized review confirms root cause, document remediation steps before applying configuration changes.'
        eradication_reason = 'Premature remediation without documented cause can erase root-cause artifacts.'
        recovery_action = 'Verify normal operations with authorized stakeholders and archive the final reviewed forensic report.'
        recovery_reason = 'Confirms safe operational recovery and preserves audit documentation.'

    details = [
        {
            'category': 'Immediate priority',
            'action': immediate_action,
            'reason': immediate_reason,
            'related_finding': related_finding_summary,
            'evidence_impact': 'Containment actions may terminate active sessions or alter volatile memory/network state.',
        },
        {
            'category': 'Evidence preservation',
            'action': preservation_action,
            'reason': preservation_reason,
            'related_finding': related_finding_summary,
            'evidence_impact': 'Read-only collection preserves originals; avoid modifying source files in place.',
        },
        {
            'category': 'Containment',
            'action': containment_action,
            'reason': containment_reason,
            'related_finding': related_finding_summary,
            'evidence_impact': 'Disruptive containment can alter timestamps, session tokens, or scheduled backup jobs.',
        },
        {
            'category': 'Further investigation',
            'action': further_action,
            'reason': f"Investigation status is {result['status'].replace('_', ' ').lower()}.",
            'related_finding': related_finding_summary,
            'evidence_impact': 'Ensure additional acquisition respects case authorization and scope.',
        },
        {
            'category': 'Eradication guidance',
            'action': eradication_action,
            'reason': eradication_reason,
            'related_finding': related_finding_summary,
            'evidence_impact': 'Configuration changes alter system baseline state; record timestamps carefully.',
        },
        {
            'category': 'Recovery verification',
            'action': recovery_action,
            'reason': recovery_reason,
            'related_finding': related_finding_summary,
            'evidence_impact': 'Retain verified evidence packages and custody logs after closure.',
        },
    ]
    for item in details:
        item.update({'related_evidence_ids': evidence_ids, 'human_review_required': True})

    inputs_dump = body.model_dump()
    inputs_fp = hashlib.sha256(
        json.dumps({**inputs_dump, 'assessment_revision': result['assessment_revision']}, sort_keys=True).encode()
    ).hexdigest()[:16]
    plan = {
        'generated_at': now(),
        'assessment_revision': result['assessment_revision'],
        'inputs_fingerprint': inputs_fp,
        'priority': priority,
        'actions': [x['action'] for x in details],
        'action_details': details,
        'warnings': ['Evidence integrity issue requires review.'] if result['integrity_warning'] else [],
        'advisory_only': True,
        'fresh': True,
        'inputs': inputs_dump,
    }
    with connect() as c:
        meta = dict(case['case_metadata'])
        meta['severity'] = body.severity
        meta.setdefault('response_activity', []).append({
            'timestamp': plan['generated_at'],
            'kind': 'Response plan generated',
            'description': priority,
        })
        c.execute('UPDATE cases SET response=?,case_metadata=? WHERE id=?', (json.dumps(plan), json.dumps(meta), cid))
    return plan


@app.patch('/api/cases/{cid}/response')
def update_response_checklist(cid: str, body: ResponseChecklistIn):
    cobj = getcase(cid)
    plan = cobj['response']
    if not plan:
        fail('Generate a response plan first')
    if body.status not in ('pending', 'reviewed', 'recommended', 'recorded_completed'):
        fail('Invalid checklist status')
    if body.index >= len(plan.get('actions', [])):
        fail('Invalid action index')
    checklist = plan.setdefault('checklist', {})
    checklist[str(body.index)] = {'status': body.status, 'notes': body.notes, 'updated_at': now()}
    meta = dict(cobj['case_metadata'])
    meta.setdefault('response_activity', []).append({
        'timestamp': checklist[str(body.index)]['updated_at'],
        'kind': 'Response checklist updated',
        'description': f'Action {body.index + 1}: {body.status}',
    })
    with connect() as c:
        c.execute('UPDATE cases SET response=?,case_metadata=? WHERE id=?', (json.dumps(plan), json.dumps(meta), cid))
    return plan


@app.get('/api/cases/{cid}/response')
def get_response(cid: str):
    return getcase(cid)['response']


# In-memory bounded snapshot cache keyed by snapshot_id for byte-identical Preview + Download
REPORT_SNAPSHOTS: dict[str, dict] = {}


@app.get('/api/cases/{cid}/report')
def report(
    cid: str,
    report_type: str = 'detailed',
    preview: bool = False,
    snapshot_id: str | None = Query(default=None),
):
    if report_type not in ('summary', 'detailed'):
        fail('Report type must be summary or detailed')

    integrity_changed = verify_case(cid, active_only=True)
    result = assess(cid, save=True, check_integrity=False)
    cobj = getcase(cid)
    case_ref = _case_display_ref(cobj)
    review = cobj.get('review')
    review_freshness = 'reviewed' if review and review.get('fresh', True) else 'outdated' if review else 'unreviewed'

    ev_all = _list_evidence_raw(cid, include_inactive=True)
    active_ev = [e for e in ev_all if e['is_active']]
    ws_rev = _workspace_revision(cobj, active_ev, result)

    if snapshot_id:
        snap = REPORT_SNAPSHOTS.get(snapshot_id)
        if not snap or snap['case_id'] != cid or snap['report_type'] != report_type:
            fail('Report snapshot not found; refresh preview to generate a current snapshot.', status=404)
        if (
            integrity_changed
            or snap['assessment_revision'] != result['assessment_revision']
            or snap['workspace_revision'] != ws_rev
            or snap['review_freshness'] != review_freshness
        ):
            fail('Report snapshot is outdated because investigation, review, response, or integrity state changed; regenerate the preview.', status=409, code='STALE_REPORT_SNAPSHOT')
        pdf_bytes = snap['pdf_bytes']
        generated_at = snap['generated_at']
    else:
        tl = _timeline_rows(cid)
        hist = investigation_history(cid)
        with connect() as c:
            custody_rows = [
                dict(r)
                for r in c.execute(
                    'SELECT custody_history.* FROM custody_history JOIN evidence ON evidence.id=custody_history.evidence_id WHERE evidence.case_id=? ORDER BY custody_history.rowid',
                    (cid,),
                )
            ]
        generated_at = now()
        buf = make_report(cobj, result, ev_all, tl, hist, custody_rows, generated_at, report_type == 'detailed')
        pdf_bytes = buf.getvalue()
        snapshot_id = uid()
        if len(REPORT_SNAPSHOTS) > 40:
            REPORT_SNAPSHOTS.pop(next(iter(REPORT_SNAPSHOTS)))
        REPORT_SNAPSHOTS[snapshot_id] = {
            'snapshot_id': snapshot_id,
            'case_id': cid,
            'report_type': report_type,
            'assessment_revision': result['assessment_revision'],
            'workspace_revision': ws_rev,
            'generated_at': generated_at,
            'review_freshness': review_freshness,
            'pdf_bytes': pdf_bytes,
        }

    if not preview:
        ev_active = _list_evidence_raw(cid, include_inactive=False)
        with connect() as c:
            for e in ev_active:
                custody(c, e['id'], 'REPORT_EXPORTED', f'{report_type} snapshot {snapshot_id[:8]}')

    disposition = 'inline' if preview else 'attachment'
    suffix = 'Detailed_Report' if report_type == 'detailed' else 'Summary'
    filename = f'AxiomDFIR_{case_ref}_{suffix}.pdf'
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type='application/pdf',
        headers={
            'Content-Disposition': f'{disposition}; filename="{filename}"',
            'X-Axiom-Snapshot-Id': snapshot_id,
            'X-Axiom-Case-Id': cid,
            'X-Axiom-Assessment-Revision': result['assessment_revision'],
            'X-Axiom-Workspace-Revision': ws_rev,
            'X-Axiom-Report-Type': report_type,
            'X-Axiom-Generated-At': generated_at,
            'X-Axiom-Review-Freshness': review_freshness,
            'X-Axiom-Integrity-Changed': 'true' if integrity_changed else 'false',
        },
    )


def manifests(root=DATA):
    return [json.loads(p.read_text()) for p in sorted(root.glob('*/manifest.json'))]


def fixture(scenario, source, root=DATA):
    folder = root / scenario
    for ext in ('csv', 'json'):
        p = folder / f'{source}.{ext}'
        if p.is_file():
            return p
    fail('Source unavailable', 404)


def _manifest_sources(manifest: dict) -> dict:
    avail = manifest.get('available_sources', {})
    auth = manifest.get('source_authorization', {})
    costs = manifest.get('estimated_collection_costs', {})
    return {
        s: {
            'available': bool(avail.get(s, True)),
            'authorized': bool(auth.get(s, True)),
            'cost': float(costs.get(s, COSTS[s])),
            'no_additional_evidence': False,
            'supplementary_available': False,
        }
        for s in COSTS
    }


def demo_release(cid, source, acquisition_mode='manual'):
    cobj = getcase(cid)
    if not cobj['scenario'] or cobj['scenario'] not in {x['scenario_id'] for x in manifests()}:
        fail('Not a demo case')
    if source not in COSTS or not cobj['sources'][source]['available'] or not cobj['sources'][source]['authorized']:
        fail('Source is unavailable or unauthorized')
    f = fixture(cobj['scenario'], source)
    result = upload(
        cid,
        source,
        f.name,
        f.read_bytes(),
        {
            'source_description': 'Synthetic laboratory fixture',
            'collector': 'Demo investigator',
            'acquisition_method': f'Controlled fixture ({acquisition_mode})',
            'acquired_at': now(),
            'authorized': True,
            'synthetic': True,
            'provenance_notes': f'Synthetic demonstration data released via {acquisition_mode} mode',
        },
        acquisition_origin=acquisition_mode,
    )
    assess(cid, save=True, check_integrity=False)
    return result


@app.get('/api/demo/scenarios')
def scenarios():
    return manifests()


@app.post('/api/demo/load')
def load_demo(body: DemoIn):
    manifest = next((m for m in manifests() if m['scenario_id'] == body.scenario_id), None)
    if not manifest:
        fail('Scenario not found', 404)
    sources = _manifest_sources(manifest)
    metadata = {
        'investigator': manifest.get('default_investigator', 'Lab investigator'),
        'severity': manifest.get('default_severity', 'medium'),
        'scope': validate_scope(manifest.get('default_scope', {})),
        'baseline_notes': manifest.get('baseline_notes', ''),
        'synthetic': True,
    }
    cobj = newcase(
        'Demo: ' + manifest['display_name'],
        manifest.get('description', 'Synthetic controlled scenario'),
        body.scenario_id,
        sources,
        metadata=metadata,
    )
    demo_release(cobj['id'], manifest.get('initial_source', 'network'), acquisition_mode='initial')
    return getcase(cobj['id'])


@app.post('/api/demo/{cid}/release-evidence')
def release(cid: str, body: ReleaseIn):
    return demo_release(cid, body.source_type, acquisition_mode=body.acquisition_mode)


@app.post('/api/demo/{cid}/reset')
def reset(cid: str):
    cobj = getcase(cid)
    if cobj['scenario'] not in {x['scenario_id'] for x in manifests()}:
        fail('Only a designated demo case can be reset')
    manifest = next(x for x in manifests() if x['scenario_id'] == cobj['scenario'])
    sources = _manifest_sources(manifest)
    metadata = {
        'investigator': manifest.get('default_investigator', 'Lab investigator'),
        'severity': manifest.get('default_severity', 'medium'),
        'scope': validate_scope(manifest.get('default_scope', {})),
        'baseline_notes': manifest.get('baseline_notes', ''),
        'synthetic': True,
    }
    with connect() as c:
        c.execute('DELETE FROM investigation_results WHERE case_id=?', (cid,))
        c.execute('DELETE FROM evidence WHERE case_id=?', (cid,))
        c.execute(
            'UPDATE cases SET review=NULL,response=NULL,sources=?,case_metadata=? WHERE id=?',
            (json.dumps(sources), json.dumps(metadata), cid),
        )
    folder = ROOT / 'evidence' / cid
    if folder.exists():
        shutil.rmtree(folder)
    demo_release(cid, manifest.get('initial_source', 'network'), acquisition_mode='initial')
    return getcase(cid)


@app.post('/api/demo/invalidation-demo')
def disposable_invalidation_demo():
    cobj = load_demo(DemoIn(scenario_id='account_compromise'))
    cid = cobj['id']
    item = next(e for e in list_evidence(cid) if e['source_type'] == 'network')
    before = assess(cid, save=True, check_integrity=True)
    stored = path(getev(item['id']))
    with stored.open('ab') as f:
        f.write(b'\n# controlled demo modification\n')
    integrity = verify(item['id'])
    after = assess(cid, save=True, check_integrity=False)
    return {
        'case_id': cid,
        'evidence_id': item['id'],
        'integrity_status': integrity,
        'before': before,
        'after': after,
        'timeline': timeline(cid),
        'custody': history_custody(item['id']),
        'message': 'A newly created disposable synthetic case was modified; original fixture and other cases were not changed.',
    }


@app.post('/api/demo/tamper-demo')
def built_in_tamper_demo():
    original = (DATA / 'account_compromise' / 'network.csv').read_bytes()
    modified = original + b'\n# controlled modification\n'
    original_hash = hashlib.sha256(original).hexdigest()
    modified_hash = hashlib.sha256(modified).hexdigest()
    return {
        'original_sha256': original_hash,
        'modified_sha256': modified_hash,
        'match': original_hash == modified_hash,
        'description': 'Synthetic sample compared in memory; source fixture remains unchanged.',
    }


@app.post('/api/demo/tamper-check')
async def tamper(original: UploadFile = File(...), modified: UploadFile = File(...)):
    a = await original.read(MAX + 1)
    b = await modified.read(MAX + 1)
    if not a or not b or max(len(a), len(b)) > MAX:
        fail('Both files must be nonempty and within the size limit')
    h1 = hashlib.sha256(a).hexdigest()
    h2 = hashlib.sha256(b).hexdigest()
    return {'original_sha256': h1, 'modified_sha256': h2, 'match': h1 == h2}


class ResearchConfig(BaseModel):
    scenarios: list[str] | None = None
    dataset: str = 'expanded'
    support_threshold: float = Field(default=0.8, ge=0.34, le=1)
    contradiction_risk_threshold: float = Field(default=0.2, ge=0, le=1)
    cost_aware: bool = True
    costs: dict[str, float] = Field(default_factory=lambda: dict(COSTS))
    variation_id: str | None = None


def _research_variations():
    """Documented deterministic experimental variations separate from the five primary scenarios."""
    return [
        {
            'variation_id': 'var_high_cost_auth',
            'display_name': 'Variation: High-Cost Auth (Account Compromise)',
            'base_scenario': 'account_compromise',
            'truth': 'account_compromise',
            'costs': {'network': 4, 'authentication': 25, 'file_activity': 5},
            'available_sources': {'network': True, 'authentication': True, 'file_activity': True},
            'authorized_sources': {'network': True, 'authentication': True, 'file_activity': True},
            'inject_missing_baseline': False,
            'notes': 'Higher authentication acquisition cost tests cost-aware ranking vs pure information gain.',
        },
        {
            'variation_id': 'var_auth_unavailable',
            'display_name': 'Variation: Auth Unavailable (Authorized Backup)',
            'base_scenario': 'authorized_backup',
            'truth': 'authorized_backup',
            'costs': {'network': 4, 'authentication': 3, 'file_activity': 5},
            'available_sources': {'network': True, 'authentication': False, 'file_activity': True},
            'authorized_sources': {'network': True, 'authentication': True, 'file_activity': True},
            'inject_missing_baseline': False,
            'notes': 'Tests backup corroboration when authentication logs are unavailable.',
        },
        {
            'variation_id': 'var_missing_baseline',
            'display_name': 'Variation: Missing Baseline (Unknown Context)',
            'base_scenario': 'account_compromise',
            'truth': 'account_compromise',
            'costs': {'network': 4, 'authentication': 3, 'file_activity': 5},
            'available_sources': {'network': True, 'authentication': True, 'file_activity': True},
            'authorized_sources': {'network': True, 'authentication': True, 'file_activity': True},
            'inject_missing_baseline': True,
            'notes': 'Strips expected_transfer, source_known, and expected_activity in memory so missing baseline context stays unknown and leads to appropriate abstention.',
        },
    ]


@app.get('/api/research/variations')
def research_variations():
    return _research_variations()


def _parse_variation_events(scenario: str, source: str, root: Path, strip_baselines: bool) -> list[dict]:
    f = fixture(scenario, source, root)
    parsed = parse(f.read_bytes(), source, f.name)
    out = []
    for row in parsed:
        det = dict(row['details'])
        if strip_baselines:
            if source == 'authentication':
                det.pop('source_known', None)
            elif source == 'file_activity':
                det.pop('expected_activity', None)
            elif source == 'network':
                det.pop('expected_transfer', None)
                det.pop('expected_destination', None)
        out.append({'source_type': source, 'timestamp_utc': row['timestamp_utc'], 'details': det})
    return out


@app.post('/api/research/compare')
def research(config: ResearchConfig | None = None):
    config = config or ResearchConfig()
    if config.dataset not in ('expanded', 'original'):
        fail('Dataset must be expanded or original')
    if set(config.costs) != set(COSTS) or any(not math.isfinite(v) or v < 0 or v > 10000 for v in config.costs.values()):
        fail('Provide nonnegative modeled costs for all evidence categories')
    root = DATA if config.dataset == 'expanded' else DATA.parent / 'datasets_original'
    available_manifests = manifests(root)
    names = {m['scenario_id'] for m in available_manifests}

    applied_variation = None
    if config.variation_id:
        applied_variation = next((v for v in _research_variations() if v['variation_id'] == config.variation_id), None)
        if not applied_variation:
            fail('Unknown experimental variation', 404)
        base_manifest = next((m for m in available_manifests if m['scenario_id'] == applied_variation['base_scenario']), None)
        if not base_manifest:
            fail('Variation base scenario unavailable in selected dataset', 400)
        # Validate that variation does not claim unavailable fixture files exist
        for s, is_avail in applied_variation['available_sources'].items():
            if is_avail and not base_manifest['available_sources'].get(s):
                fail(f"Variation requires '{s}' fixture which is unavailable in {applied_variation['base_scenario']}")
        selected = [base_manifest]
        effective_costs = dict(applied_variation['costs'])
    else:
        if config.scenarios is not None and (
            not config.scenarios or len(set(config.scenarios)) != len(config.scenarios) or not set(config.scenarios) <= names
        ):
            fail('Select at least one valid scenario, without duplicates')
        selected = [m for m in available_manifests if config.scenarios is None or m['scenario_id'] in config.scenarios]
        effective_costs = dict(config.costs)

    truths = {
        'account_compromise': 'account_compromise',
        'insider_misuse': 'insider_misuse',
        'authorized_backup': 'authorized_backup',
        'incomplete_evidence': None,
        'contradictory_evidence': 'authorized_backup',
    }
    rows = []
    for manifest in selected:
        scenario = manifest['scenario_id']
        scope = manifest.get('default_scope', {})
        avail_map = applied_variation['available_sources'] if applied_variation else manifest['available_sources']
        auth_map = applied_variation.get('authorized_sources', {}) if applied_variation else manifest.get('source_authorization', {})
        available = [s for s in COSTS if avail_map.get(s) and auth_map.get(s, True)]
        strip_baselines = bool(applied_variation and applied_variation.get('inject_missing_baseline'))
        truth = applied_variation['truth'] if applied_variation else truths[scenario]

        # Precompute full available evidence assessment for evaluation-only sufficiency & premature stop audit
        full_events = []
        for available_source in available:
            full_events.extend(_parse_variation_events(scenario, available_source, root, strip_baselines))
        full_scoped = [e for e in classify_event_relevance(full_events, scope) if e['relevance_level'] != 'background']
        full_observations = observations(full_scoped)
        full_p = evaluate_hypotheses(full_observations)
        full_leaders = [HYPOTHESES[i] for i, v in enumerate(full_p) if math.isclose(v, max(full_p), abs_tol=1e-9)]
        full_lead = full_leaders[0] if len(full_leaders) == 1 else None
        full_contradiction = any(
            max(MODEL[s][o]) > RULES['contradiction_likelihood_ratio'] * MODEL[s][o][full_p.index(max(full_p))]
            for s, o in full_observations.items()
            if o in MODEL[s]
        )
        expected_sufficient = bool(
            full_lead
            and max(full_p) >= config.support_threshold
            and sum(x != 'unknown' for x in full_observations.values()) >= 2
            and not full_contradiction
        )

        for strategy in ('exhaustive', 'static', 'adaptive', 'adaptive_v2'):
            acquired = []
            ev = []
            progression = []
            p = [1 / 3] * 3
            stop_reason = 'all available sources collected'
            while True:
                if not acquired:
                    source = manifest.get('initial_source', 'network')
                else:
                    scoped = [e for e in classify_event_relevance(ev, scope) if e['relevance_level'] != 'background']
                    obs = observations(scoped)
                    p = evaluate_hypotheses(obs)
                    lead_index = p.index(max(p))
                    contradiction = any(
                        max(MODEL[s][o]) > RULES['contradiction_likelihood_ratio'] * MODEL[s][o][lead_index]
                        for s, o in obs.items()
                        if o in MODEL[s]
                    )
                    remaining = [s for s in available if s not in acquired]
                    sufficient = max(p) >= config.support_threshold and sum(x != 'unknown' for x in obs.values()) >= 2 and not contradiction
                    candidates = {s: {'available': s in remaining, 'authorized': auth_map.get(s, True), 'cost': effective_costs[s]} for s in COSTS}
                    ranked = rank_sources(p, candidates, config.cost_aware, config.support_threshold)
                    v2_pending = any((r['potential_contradiction_risk'] or 0) >= config.contradiction_risk_threshold for r in ranked) or (
                        obs.get('network') == 'unexpected_network_transfer' and 'file_activity' in remaining
                    )
                    if not remaining:
                        break
                    if strategy != 'exhaustive' and sufficient and not (strategy == 'adaptive_v2' and v2_pending):
                        stop_reason = 'automatic sufficiency'
                        break
                    if strategy in ('adaptive', 'adaptive_v2'):
                        source = ranked[0]['source_type']
                    else:
                        source = next(s for s in ('file_activity', 'authentication', 'network') if s in remaining)
                ev += _parse_variation_events(scenario, source, root, strip_baselines)
                acquired.append(source)
                scoped_step = [e for e in classify_event_relevance(ev, scope) if e['relevance_level'] != 'background']
                progression.append({'step': len(acquired), 'source_type': source, 'entropy_bits': entropy(evaluate_hypotheses(observations(scoped_step)))})

            scoped_final = [e for e in classify_event_relevance(ev, scope) if e['relevance_level'] != 'background']
            obs = observations(scoped_final)
            p = evaluate_hypotheses(obs)
            leaders = [HYPOTHESES[i] for i, v in enumerate(p) if math.isclose(v, max(p), abs_tol=1e-9)]
            lead = leaders[0] if len(leaders) == 1 else None
            contradiction = any(
                max(MODEL[s][o]) > RULES['contradiction_likelihood_ratio'] * MODEL[s][o][p.index(max(p))]
                for s, o in obs.items()
                if o in MODEL[s]
            )
            sufficient = max(p) >= config.support_threshold and sum(x != 'unknown' for x in obs.values()) >= 2 and not contradiction
            outcome = 'inconclusive' if not sufficient or not lead else 'correct' if lead == truth else 'incorrect'

            init_scoped = [
                e for e in classify_event_relevance([x for x in ev if x['source_type'] == manifest.get('initial_source', 'network')], scope)
                if e['relevance_level'] != 'background'
            ]
            initial_entropy = entropy(evaluate_hypotheses(observations(init_scoped)))

            withheld = bool(
                lead
                and any(
                    source not in acquired
                    and out_val in MODEL[source]
                    and max(MODEL[source][out_val]) > RULES['contradiction_likelihood_ratio'] * MODEL[source][out_val][HYPOTHESES.index(lead)]
                    for source, out_val in full_observations.items()
                )
            )
            changed = bool(lead and (full_p[HYPOTHESES.index(lead)] < config.support_threshold or full_p.index(max(full_p)) != HYPOTHESES.index(lead)))
            premature = stop_reason == 'automatic sufficiency' and bool(set(available) - set(acquired)) and (withheld or changed)

            expected_abstention = not expected_sufficient
            if outcome == 'inconclusive':
                abst_class = 'appropriate_abstention' if expected_abstention else 'unnecessary_abstention'
            else:
                abst_class = 'not_abstained'

            rows.append({
                'entropy_progression': progression,
                'entropy_reduction': initial_entropy - entropy(p),
                'scenario': applied_variation['variation_id'] if applied_variation else scenario,
                'base_scenario': scenario,
                'strategy': strategy,
                'collection_order': acquired,
                'sources_examined': len(acquired),
                'estimated_cost': sum(effective_costs[s] for s in acquired),
                'final_hypothesis': lead,
                'leading_hypotheses': leaders,
                'posterior': dict(zip(HYPOTHESES, p)),
                'final_support': max(p),
                'final_entropy': entropy(p),
                'outcome': outcome,
                'stop_reason': stop_reason,
                'premature_stop': premature,
                'contradictory_evidence_uncollected': withheld,
                'ground_truth': truth,
                'expected_sufficient': expected_sufficient,
                'expected_abstention': expected_abstention,
                'abstention_classification': abst_class,
            })

    metrics = {}
    for strategy in ('exhaustive', 'static', 'adaptive', 'adaptive_v2'):
        group = [x for x in rows if x['strategy'] == strategy]
        total = len(group)
        abstentions = [x for x in group if x['expected_abstention']]
        sufficient_cases = [x for x in group if x['expected_sufficient']]
        metrics[strategy] = {
            'correct_rate': sum(x['outcome'] == 'correct' for x in group) / total,
            'incorrect_rate': sum(x['outcome'] == 'incorrect' for x in group) / total,
            'inconclusive_rate': sum(x['outcome'] == 'inconclusive' for x in group) / total,
            'appropriate_abstentions': sum(x['outcome'] == 'inconclusive' for x in abstentions),
            'unnecessary_abstentions': sum(x['outcome'] == 'inconclusive' for x in sufficient_cases),
            'sources_examined': sum(x['sources_examined'] for x in group),
            'average_sources': sum(x['sources_examined'] for x in group) / total,
            'estimated_cost': sum(x['estimated_cost'] for x in group),
            'average_cost': sum(x['estimated_cost'] for x in group) / total,
            'premature_stops': sum(x['premature_stop'] for x in group),
            'unexamined_contradiction_count': sum(1 for x in group if x['contradictory_evidence_uncollected']),
            'expected_abstention_accuracy': sum(x['outcome'] == 'inconclusive' for x in abstentions) / len(abstentions) if abstentions else None,
        }
    baseline = metrics['exhaustive']
    for metric in metrics.values():
        metric['acquisition_reduction_percent'] = 100 * (baseline['sources_examined'] - metric['sources_examined']) / baseline['sources_examined'] if baseline['sources_examined'] else 0
        metric['cost_reduction_percent'] = 100 * (baseline['estimated_cost'] - metric['estimated_cost']) / baseline['estimated_cost'] if baseline['estimated_cost'] else None

    samples = []
    for manifest in selected:
        original = fixture(manifest['scenario_id'], manifest.get('initial_source', 'network'), root).read_bytes()
        modified = original + b'\n# controlled research modification\n'
        original_hash = hashlib.sha256(original).hexdigest()
        modified_hash = hashlib.sha256(modified).hexdigest()
        samples.append({
            'scenario': manifest['scenario_id'],
            'original_sha256': original_hash,
            'modified_sha256': modified_hash,
            'detected': original_hash != modified_hash,
            'unchanged_control_matches': original_hash == hashlib.sha256(original).hexdigest(),
        })
    tampering = {
        'samples': len(samples),
        'detected': sum(x['detected'] for x in samples),
        'unchanged_controls_matched': sum(x['unchanged_control_matches'] for x in samples),
        'results': samples,
        'method': 'SHA-256 of original fixture bytes compared with an in-memory copy containing an appended modification.',
        'limitation': 'Synthetic sample only; this does not establish universal detection or source authenticity.',
    }
    effective_config = {**config.model_dump(), 'costs': effective_costs}
    return {
        'configuration': effective_config,
        'applied_variation': applied_variation,
        'rule_version': '2.1.1',
        'results': rows,
        'metrics': metrics,
        'tampering_detection': tampering,
        'policy_notes': {
            'adaptive_v1': 'Stops automatically when posterior >= support_threshold, >=2 informative sources, and no detected contradiction.',
            'adaptive_v2': 'Preserves V1 checks and additionally delays stopping when potential contradiction risk >= threshold or network unexpected transfer lacks file_activity corroboration.',
        },
        'limitations': [
            'Synthetic scenarios and modeled collection costs are not generalizable.',
            'Automatic sufficiency is not investigator review; contradictions still require human evaluation.',
        ],
    }
