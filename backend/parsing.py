import csv, io, json, ipaddress
from datetime import datetime, timezone, timedelta
from model import RULES

REQUIRED = {
    'authentication': {'event_id', 'timestamp', 'username', 'hostname', 'source_ip', 'status'},
    'file_activity': {'event_id', 'timestamp', 'username', 'hostname', 'file_name', 'operation'},
    'network': {'event_id', 'timestamp', 'hostname', 'source_ip', 'destination_ip', 'bytes', 'direction'},
}

BOOLEAN_FIELDS = ('source_known', 'sensitive', 'expected_transfer', 'expected_destination', 'expected_activity')


def tri_state(value) -> str:
    """Three-state baseline helper: returns 'true', 'false', or 'unknown'."""
    if value is None:
        return 'unknown'
    text = str(value).strip().lower()
    if text == 'true':
        return 'true'
    if text == 'false':
        return 'false'
    return 'unknown'


def _stamp(record_or_details) -> datetime:
    d = record_or_details['details'] if 'details' in record_or_details else record_or_details
    return datetime.fromisoformat(str(d['timestamp']).replace('Z', '+00:00')).astimezone(timezone.utc)


def _refs(records):
    out = []
    for event in records:
        if 'source_references' in event:
            out.extend(event['source_references'])
        elif event.get('evidence_id') or event.get('id') or event.get('raw_reference'):
            out.append({
                'evidence_id': event.get('evidence_id'),
                'event_id': event.get('id'),
                'raw_reference': event.get('raw_reference'),
                'valid': event.get('valid', True),
            })
    return out


def _trigger_summary(event):
    d = event.get('details', {})
    return {
        'event_id': event.get('id') or d.get('event_id'),
        'raw_event_id': d.get('event_id'),
        'timestamp_utc': event.get('timestamp_utc') or d.get('timestamp'),
        'hostname': d.get('hostname'),
        'username': d.get('username'),
        'raw_reference': event.get('raw_reference'),
        'evidence_id': event.get('evidence_id'),
        'relevance_level': event.get('relevance_level', 'directly_relevant'),
    }


def _human_bytes(val) -> str:
    try:
        n = int(val)
    except (TypeError, ValueError):
        return str(val or '0 B')
    if n >= 1_000_000_000:
        return f'{n / 1_000_000_000:.2f} GB'
    if n >= 1_000_000:
        return f'{n / 1_000_000:.1f} MB'
    if n >= 1_000:
        return f'{n / 1_000:.1f} KB'
    return f'{n} B'


def human_event_description(source_type: str, details: dict) -> str:
    """Produce a clear human-readable description from actual normalized event contents."""
    d = details or {}
    if source_type == 'authentication':
        status = (d.get('status') or '').lower()
        src_ip = d.get('source_ip') or 'unknown IP'
        known = tri_state(d.get('source_known'))
        if status == 'success':
            if known == 'false':
                return f'Successful login from unfamiliar source ({src_ip})'
            if known == 'true':
                return f'Successful login from known source ({src_ip})'
            return f'Successful login ({src_ip}; source baseline unknown)'
        if status == 'failed':
            return f'Failed authentication attempt from {src_ip}'
        if status == 'logout':
            return f'Account logout recorded from {src_ip}'
        return f'Authentication event ({status or "unknown"})'
    if source_type == 'file_activity':
        op = (d.get('operation') or '').lower()
        fname = d.get('file_name') or 'unknown file'
        job = d.get('job_id')
        sens = 'sensitive ' if tri_state(d.get('sensitive')) == 'true' else ''
        access = (d.get('access_type') or '').lower()
        if op == 'backup_started':
            return f'Backup job {job or "unnumbered"} started for {fname}'
        if op == 'backup_completed':
            jstat = (d.get('job_status') or 'unknown').lower()
            dest = d.get('destination_ip') or 'unspecified destination'
            return f'Backup job {job or "unnumbered"} completed ({jstat}) for {fname} to {dest}'
        prefix = 'Interactive ' if access == 'interactive' else 'Service ' if access == 'service' else ''
        return f'{prefix}{op or "access"} on {sens}file {fname}'.strip().capitalize()
    if source_type == 'network':
        direction = (d.get('direction') or '').lower()
        size = _human_bytes(d.get('bytes'))
        dest = d.get('destination_ip') or 'unknown'
        src = d.get('source_ip') or 'unknown'
        exp_t = tri_state(d.get('expected_transfer'))
        exp_d = tri_state(d.get('expected_destination'))
        note = ''
        if exp_t == 'false' or exp_d == 'false':
            note = ' (marked unexpected)'
        elif exp_t == 'true':
            note = ' (marked expected)'
        if direction == 'outbound':
            return f'Outbound transfer ({size}) to {dest}{note}'
        if direction == 'inbound':
            return f'Inbound traffic ({size}) from {src}{note}'
        return f'Network flow ({size})'
    return f'Recorded {source_type.replace("_", " ")} event'


def event_fingerprint(source, details, timestamp_utc):
    """Identify re-exports of the same record without collapsing different IDs."""
    common = ('event_id', 'hostname')
    fields = {
        'authentication': ('username', 'source_ip', 'status', 'session_id'),
        'network': ('source_ip', 'destination_ip', 'bytes', 'direction', 'session_id'),
        'file_activity': ('username', 'file_name', 'operation', 'session_id', 'job_id'),
    }
    values = []
    for key in common + fields[source]:
        value = str(details.get(key, '')).strip()
        if key in ('source_ip', 'destination_ip') and value:
            value = str(ipaddress.ip_address(value))
        elif key == 'bytes' and value:
            value = str(int(value))
        elif key in ('status', 'direction', 'operation'):
            value = value.lower()
        values.append(value)
    return (source, timestamp_utc, *values)


def parse(data, source, filename):
    if source not in REQUIRED:
        raise ValueError('Unsupported evidence category')
    if not data:
        raise ValueError('Empty evidence file')
    ext = filename.rsplit('.', 1)[-1].lower()
    if ext not in (['csv', 'json'] if source == 'file_activity' else ['csv']):
        raise ValueError('Unsupported evidence format')
    try:
        text = data.decode('utf-8-sig')
        if ext == 'json':
            rows = json.loads(text)
            if not isinstance(rows, list) or not rows or any(not isinstance(r, dict) for r in rows):
                raise ValueError('Expected a nonempty JSON array of objects')
        else:
            reader = csv.DictReader(io.StringIO(text), strict=True)
            if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError('Invalid CSV headers')
            rows = list(reader)
        if not rows:
            raise ValueError('No records found')
        normalized = []
        seen = set()
        event_ids = {}
        for i, row in enumerate(rows, 1):
            location = f'{filename} {"item" if ext == "json" else "row"} {i if ext == "json" else i + 1}'
            if None in row:
                raise ValueError(f'{location}: extra CSV fields; expected one field per header')
            if any(v is None for v in row.values()):
                raise ValueError(f'{location}: missing CSV field; expected one field per header')
            if any(isinstance(v, (dict, list)) for v in row.values()):
                raise ValueError(f'{location}: fields must be scalar values')
            missing = [k for k in REQUIRED[source] if row.get(k) is None or str(row.get(k)).strip() == '']
            if missing:
                raise ValueError(f'{location}: missing required fields: {", ".join(sorted(missing))}')
            stamp = datetime.fromisoformat(str(row['timestamp']).replace('Z', '+00:00'))
            if stamp.tzinfo is None:
                raise ValueError(f'Row {i}: timestamp requires timezone')
            for field in ('source_ip', 'destination_ip'):
                if row.get(field):
                    ipaddress.ip_address(str(row[field]))
            if source == 'network':
                if int(row['bytes']) < 0:
                    raise ValueError(f'Row {i}: negative bytes')
                if row['direction'] not in ('inbound', 'outbound'):
                    raise ValueError(f'Row {i}: invalid direction')
            if source == 'authentication' and row['status'] not in ('success', 'failed', 'logout'):
                raise ValueError(f'Row {i}: invalid authentication status')
            if source == 'file_activity' and row.get('bytes_transferred') not in (None, '') and int(row['bytes_transferred']) < 0:
                raise ValueError(f'{location}: bytes_transferred must be a nonnegative integer')
            if source == 'file_activity' and row['operation'] not in ('open', 'read', 'write', 'copy', 'backup_started', 'backup_completed'):
                raise ValueError(f'Row {i}: invalid file operation')
            if source == 'file_activity' and row.get('job_status') not in (None, '') and str(row['job_status']).strip().lower() not in ('success', 'failed', 'cancelled', 'pending', 'running'):
                raise ValueError(f'{location}: invalid categorical job_status')
            for field in BOOLEAN_FIELDS:
                if field in row and row[field] not in (None, '') and str(row[field]).strip().lower() not in ('true', 'false'):
                    raise ValueError(f'{location}: {field} must be true or false')
            clean = {str(k): str(v).strip() for k, v in row.items() if k is not None and v is not None}
            canonical = {k: (v.lower() if k in BOOLEAN_FIELDS else v) for k, v in clean.items()}
            canonical['timestamp'] = stamp.astimezone(timezone.utc).isoformat()
            key = json.dumps(canonical, sort_keys=True)
            if clean['event_id'] in event_ids and event_ids[clean['event_id']] != key:
                raise ValueError(f'{location}: conflicting event_id {clean["event_id"]}')
            event_ids[clean['event_id']] = key
            if key in seen:
                continue
            seen.add(key)
            normalized.append({
                'timestamp_utc': stamp.astimezone(timezone.utc).isoformat(),
                'raw_reference': f'{"item" if ext == "json" else "row"}:{i + (ext == "csv")}',
                'details': clean,
            })
        return normalized
    except (ValueError, UnicodeDecodeError, csv.Error, TypeError, OverflowError) as e:
        raise ValueError(f'Invalid evidence in {locals().get("location", filename)}: {e}') from e


def _relevance_summary(records):
    levels = {r.get('relevance_level', 'directly_relevant') for r in records}
    if not levels:
        return 'directly_relevant'
    if len(levels) == 1:
        return next(iter(levels))
    if 'directly_relevant' in levels and 'contextually_relevant' in levels:
        return 'mixed_direct_and_contextual'
    return next(iter(levels))


def evaluate_rules(events):
    """Single deterministic forensic rule evaluator producing structured findings and model outcomes."""
    by = {s: [] for s in REQUIRED}
    for e in events:
        if e.get('source_type') in by:
            by[e['source_type']].append(e)

    findings = []

    # 1. Authentication
    auth = by['authentication']
    if auth:
        outcome = 'unknown'
        rule = 'AUTHENTICATION-UNKNOWN'
        description = 'Authentication baseline context is missing or insufficient to establish normal vs. unusual activity.'
        used = []
        limitations = []
        conflicting = []

        if any(e.get('conflicting_fields') or e.get('possible_duplicate_event_ids') for e in auth):
            used = [e for e in auth if e.get('conflicting_fields') or e.get('possible_duplicate_event_ids')] or auth
            rule = 'AUTHENTICATION-CONFLICT'
            description = 'Conflicting or potentially duplicate authentication records prevent reliable automated classification.'
            conflicting.append('Conflicting baseline flags or duplicate event identifiers detected across authentication exports.')
            limitations.append('Source treated as unknown pending human resolution of conflicting records.')
        else:
            successes = [e for e in auth if e['details'].get('status') == 'success']
            brute_used = []
            for success in successes:
                d = success['details']
                t = _stamp(success)
                failures = [
                    r for r in auth
                    if r['details'].get('status') == 'failed'
                    and r['details'].get('username') == d.get('username')
                    and r['details'].get('hostname') == d.get('hostname')
                    and r['details'].get('source_ip') == d.get('source_ip')
                    and (not r['details'].get('session_id') or not d.get('session_id') or r['details']['session_id'] == d['session_id'])
                    and timedelta(0) <= t - _stamp(r) <= timedelta(minutes=RULES['authentication_window_minutes'])
                ]
                if len(failures) >= RULES['authentication_failures']:
                    brute_used = failures[:RULES['authentication_failures']] + [success]
                    break
            unfamiliar = [e for e in successes if tri_state(e['details'].get('source_known')) == 'false']

            if brute_used:
                outcome = 'unusual_authentication'
                rule = 'AUTH-001'
                used = brute_used
                description = 'Repeated failed authentication attempts followed by a successful login for the same account, host, and source IP.'
                limitations.append('Failed attempts followed by success do not independently establish unauthorized access.')
            elif unfamiliar:
                outcome = 'unusual_authentication'
                rule = 'AUTH-002'
                used = unfamiliar[:1]
                description = 'Successful authentication from a source IP explicitly marked unfamiliar in the supplied baseline.'
                limitations.append('An unfamiliar source baseline flag does not establish malicious compromise on its own.')
                if any(tri_state(e['details'].get('source_known')) == 'true' for e in successes):
                    conflicting.append('Other logins in the same source were marked from known sources.')
            else:
                groups = {}
                for row in successes:
                    d = row['details']
                    groups.setdefault((d.get('username'), d.get('hostname'), d.get('source_ip')), []).append(row)
                all_known = bool(successes) and all(tri_state(r['details'].get('source_known')) == 'true' for r in successes)
                qualifying = [
                    grp for grp in groups.values()
                    if len(grp) >= RULES.get('normal_auth_min_records', 2)
                    and (max(_stamp(r) for r in grp) - min(_stamp(r) for r in grp)) >= timedelta(minutes=RULES.get('normal_auth_min_span_minutes', 2))
                ]
                if all_known and qualifying:
                    outcome = 'normal_authentication'
                    rule = 'AUTH-003'
                    used = qualifying[0]
                    description = 'Repeated successful authentications from a known source over the baseline span.'
                    limitations.append('Known-source baseline labels are supplied as evidence and not independently authenticated.')
                else:
                    outcome = 'unknown'
                    rule = 'AUTHENTICATION-UNKNOWN'
                    used = auth
                    if any(tri_state(r['details'].get('source_known')) == 'unknown' for r in successes):
                        description = 'Authentication records omit source familiarity context (unknown baseline); model support is not modified.'
                    else:
                        description = 'Available authentication records do not meet normal baseline span/count or unusual login criteria.'
                    limitations.append('Missing or insufficient authentication baseline cannot be treated as suspicious or normal.')

        refs = _refs(used)
        findings.append({
            'finding_id': 'FND-AUTHENTICATION',
            'source_type': 'authentication',
            'outcome': outcome,
            'rule_id': rule,
            'title': outcome.replace('_', ' ').title(),
            'description': description,
            'status': 'unknown' if outcome == 'unknown' else 'observed',
            'relevance_level': _relevance_summary(used),
            'triggering_records': [_trigger_summary(e) for e in used],
            'evidence_ids': sorted({r['evidence_id'] for r in refs if r.get('evidence_id')}),
            'event_ids': [r['event_id'] for r in refs if r.get('event_id')],
            'source_references': refs,
            'limitations': limitations,
            'conflicting_context': conflicting,
        })

    # 2. Network
    net = by['network']
    if net:
        outcome = 'unknown'
        rule = 'NETWORK-UNKNOWN'
        description = 'Network transfer baseline context is missing or inconclusive.'
        used = []
        limitations = []
        conflicting = []

        if any(e.get('conflicting_fields') or e.get('possible_duplicate_event_ids') for e in net):
            used = [e for e in net if e.get('conflicting_fields') or e.get('possible_duplicate_event_ids')] or net
            rule = 'NETWORK-CONFLICT'
            description = 'Conflicting baseline values or ambiguous duplicate network records require human review.'
            conflicting.append('Conflicting fields or duplicate identifiers detected in network logs.')
            limitations.append('Source treated as unknown until conflicting network records are resolved.')
        elif any(tri_state(e['details'].get('expected_transfer')) == 'true' and tri_state(e['details'].get('expected_destination')) == 'false' for e in net):
            used = [e for e in net if tri_state(e['details'].get('expected_transfer')) == 'true' and tri_state(e['details'].get('expected_destination')) == 'false']
            rule = 'NETWORK-CONFLICT'
            description = 'Contradictory baseline flags on network record (expected_transfer=true with expected_destination=false).'
            conflicting.append('Contradictory transfer and destination expectation flags on the same record.')
            limitations.append('Conflicting baseline flags are treated as unknown.')
        else:
            totals = {}
            for r in net:
                d = r['details']
                if d.get('direction') == 'outbound':
                    totals.setdefault((d.get('hostname'), d.get('source_ip'), d.get('destination_ip')), []).append(r)
            unexpected_window = []
            for records in totals.values():
                for r in records:
                    t = _stamp(r)
                    window = [
                        a for a in records
                        if timedelta(0) <= _stamp(a) - t <= timedelta(minutes=RULES['network_window_minutes'])
                    ]
                    if sum(int(a['details']['bytes']) for a in window) >= RULES['network_outbound_bytes'] and any(
                        tri_state(a['details'].get('expected_transfer')) == 'false'
                        or tri_state(a['details'].get('expected_destination')) == 'false'
                        for a in window
                    ):
                        unexpected_window = window
                        break
                if unexpected_window:
                    break

            if unexpected_window:
                outcome = 'unexpected_network_transfer'
                rule = 'NET-001'
                used = unexpected_window
                description = 'Correlated outbound transfer exceeded the laboratory volume threshold and was explicitly marked unexpected.'
                limitations.append('A large unexpected outbound transfer does not by itself prove unauthorized exfiltration.')
            else:
                all_expected = all(
                    tri_state(r['details'].get('expected_transfer')) == 'true'
                    and tri_state(r['details'].get('expected_destination')) != 'false'
                    for r in net
                )
                if all_expected:
                    outcome = 'expected_network_activity'
                    rule = 'NET-002'
                    used = net
                    description = 'Observed network flows are explicitly marked expected in the supplied baseline.'
                    limitations.append('Expected transfer documentation is supplied as evidence and not independently verified.')
                else:
                    outcome = 'unknown'
                    rule = 'NETWORK-UNKNOWN'
                    used = net
                    description = 'Network records lack explicit baseline flags (unknown expectation); model support is not modified.'
                    limitations.append('Missing baseline context is not converted into suspicious network activity.')

        refs = _refs(used)
        findings.append({
            'finding_id': 'FND-NETWORK',
            'source_type': 'network',
            'outcome': outcome,
            'rule_id': rule,
            'title': outcome.replace('_', ' ').title(),
            'description': description,
            'status': 'unknown' if outcome == 'unknown' else 'observed',
            'relevance_level': _relevance_summary(used),
            'triggering_records': [_trigger_summary(e) for e in used],
            'evidence_ids': sorted({r['evidence_id'] for r in refs if r.get('evidence_id')}),
            'event_ids': [r['event_id'] for r in refs if r.get('event_id')],
            'source_references': refs,
            'limitations': limitations,
            'conflicting_context': conflicting,
        })

    # 3. File Activity
    files = by['file_activity']
    if files:
        outcome = 'unknown'
        rule = 'FILE_ACTIVITY-UNKNOWN'
        description = 'File activity records lack sufficient baseline or corroborating context.'
        used = []
        limitations = []
        conflicting = []

        if any(e.get('conflicting_fields') or e.get('possible_duplicate_event_ids') for e in files):
            used = [e for e in files if e.get('conflicting_fields') or e.get('possible_duplicate_event_ids')] or files
            rule = 'FILE_ACTIVITY-CONFLICT'
            description = 'Conflicting fields or ambiguous duplicate file-activity records prevent reliable classification.'
            conflicting.append('Conflicting or duplicate file-activity identifiers detected.')
            limitations.append('Source treated as unknown pending human resolution.')
        else:
            outbound_net = [n for n in net if n['details'].get('direction') == 'outbound']
            backup_used = []
            for item in files:
                d = item['details']
                if (
                    d.get('operation') == 'backup_completed'
                    and str(d.get('job_id') or '').strip()
                    and str(d.get('authorization_reference') or '').strip()
                    and str(d.get('job_status') or '').strip().lower() == 'success'
                    and str(d.get('destination_ip') or '').strip()
                ):
                    starts = [
                        s for s in files
                        if s['details'].get('operation') == 'backup_started'
                        and s['details'].get('job_id') == d.get('job_id')
                        and s['details'].get('hostname') == d.get('hostname')
                        and s['details'].get('file_name') == d.get('file_name')
                        and all(
                            not s['details'].get(k) or s['details'].get(k) == d.get(k)
                            for k in ('destination_ip', 'authorization_reference')
                        )
                        and timedelta(0) <= _stamp(item) - _stamp(s) <= timedelta(minutes=RULES.get('backup_job_window_minutes', 30))
                    ]
                    matching_net = [
                        n for n in outbound_net
                        if n['details'].get('hostname') == d.get('hostname')
                        and n['details'].get('destination_ip') == d.get('destination_ip')
                        and (not d.get('bytes_transferred') or int(n['details']['bytes']) == int(d['bytes_transferred']))
                        and abs(_stamp(n) - _stamp(item)) <= timedelta(minutes=5)
                    ]
                    if starts and matching_net:
                        backup_used = [starts[0], item, matching_net[0]]
                        break

            interactive_used = [
                e for e in files
                if tri_state(e['details'].get('sensitive')) == 'true'
                and (e['details'].get('access_type') or '').lower() == 'interactive'
                and tri_state(e['details'].get('expected_activity')) == 'false'
            ]

            missing_interactive_baseline = any(
                tri_state(e['details'].get('sensitive')) == 'true'
                and (e['details'].get('access_type') or '').lower() == 'interactive'
                and tri_state(e['details'].get('expected_activity')) == 'unknown'
                for e in files
            )
            has_uncorroborated_backup_ops = not backup_used and any(
                e['details'].get('operation') in ('backup_started', 'backup_completed') for e in files
            )

            if backup_used and interactive_used:
                outcome = 'unknown'
                rule = 'FILE_ACTIVITY-CONFLICT'
                used = backup_used + interactive_used[:1]
                description = 'Both a corroborated backup execution and unusual interactive sensitive file access appear in scope.'
                conflicting.append('Competing corroborated backup and unusual interactive access patterns within the same category.')
                limitations.append('Conflicting file-activity signals are treated as unknown for Bayesian scoring.')
            elif backup_used:
                outcome = 'corroborated_backup_execution'
                rule = 'FILE-001'
                used = backup_used
                description = 'A documented completed backup job matches its start record and outbound network transfer by host, destination, and time.'
                limitations += [
                    'A documented authorization reference is not independently authenticated.',
                    'This finding reuses network evidence; independence between file and network observations is approximate.',
                ]
            elif interactive_used:
                outcome = 'unusual_interactive_file_access'
                rule = 'FILE-002'
                used = interactive_used[:1]
                description = 'Interactive access to a designated sensitive file was explicitly marked unexpected in the baseline.'
                limitations.append('This laboratory rule does not establish intent or unauthorized access.')
            elif missing_interactive_baseline or has_uncorroborated_backup_ops:
                outcome = 'unknown'
                rule = 'FILE_ACTIVITY-UNKNOWN'
                used = files
                if missing_interactive_baseline:
                    description = 'Sensitive interactive file access omits expected_activity baseline; missing context is treated as unknown.'
                    limitations.append('Missing expected_activity baseline is never converted into suspicious file activity.')
                else:
                    description = 'Backup execution records could not be corroborated with matching job start, authorization reference, status, and network flow.'
                    limitations.append('Incomplete or uncorroborated backup records do not alter hypothesis support.')
            elif all(e['details'].get('access_type') for e in files):
                outcome = 'other_documented_file_activity'
                rule = 'FILE-003'
                used = files
                description = 'Documented routine file activity with expected baseline labels.'
                limitations.append('Baseline documentation is supplied as evidence and not independently verified.')
            else:
                outcome = 'unknown'
                rule = 'FILE_ACTIVITY-UNKNOWN'
                used = files
                limitations.append('Insufficient file-activity documentation to assign a categorical outcome.')

        refs = _refs(used)
        findings.append({
            'finding_id': 'FND-FILE_ACTIVITY',
            'source_type': 'file_activity',
            'outcome': outcome,
            'rule_id': rule,
            'title': outcome.replace('_', ' ').title(),
            'description': description,
            'status': 'unknown' if outcome == 'unknown' else 'observed',
            'relevance_level': _relevance_summary(used),
            'triggering_records': [_trigger_summary(e) for e in used],
            'evidence_ids': sorted({r['evidence_id'] for r in refs if r.get('evidence_id')}),
            'event_ids': [r['event_id'] for r in refs if r.get('event_id')],
            'source_references': refs,
            'limitations': limitations,
            'conflicting_context': conflicting,
        })

    return findings


def observations(events):
    """Return source->categorical outcome map derived directly from consolidated rule evaluation."""
    return {f['source_type']: f['outcome'] for f in evaluate_rules(events)}
