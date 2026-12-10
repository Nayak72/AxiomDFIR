import csv, io, json, ipaddress
from datetime import datetime, timezone, timedelta
from model import RULES

REQUIRED={'authentication':{'event_id','timestamp','username','hostname','source_ip','status'},'file_activity':{'event_id','timestamp','username','hostname','file_name','operation'},'network':{'event_id','timestamp','hostname','source_ip','destination_ip','bytes','direction'}}

def event_fingerprint(source, details, timestamp_utc):
    """Identify re-exports of the same record without collapsing different IDs."""
    common=('event_id','hostname')
    fields={'authentication':('username','source_ip','status','session_id'),
            'network':('source_ip','destination_ip','bytes','direction','session_id'),
            'file_activity':('username','file_name','operation','session_id','job_id')}
    values=[]
    for key in common+fields[source]:
        value=str(details.get(key,'')).strip()
        if key in ('source_ip','destination_ip') and value:
            value=str(ipaddress.ip_address(value))
        elif key=='bytes' and value:
            value=str(int(value))
        elif key in ('status','direction','operation'):
            value=value.lower()
        values.append(value)
    return (source,timestamp_utc,*values)

def parse(data, source, filename):
    if source not in REQUIRED: raise ValueError('Unsupported evidence category')
    if not data: raise ValueError('Empty evidence file')
    ext=filename.rsplit('.',1)[-1].lower()
    if ext not in (['csv','json'] if source=='file_activity' else ['csv']): raise ValueError('Unsupported evidence format')
    try:
        text=data.decode('utf-8-sig')
        if ext=='json':
            rows=json.loads(text)
            if not isinstance(rows,list) or not rows or any(not isinstance(r,dict) for r in rows): raise ValueError('Expected a nonempty JSON array of objects')
        else:
            reader=csv.DictReader(io.StringIO(text),strict=True)
            if not reader.fieldnames or len(reader.fieldnames)!=len(set(reader.fieldnames)): raise ValueError('Invalid CSV headers')
            rows=list(reader)
        if not rows: raise ValueError('No records found')
        normalized=[]; seen=set()
        event_ids={}
        for i,row in enumerate(rows,1):
            location=f'{filename} {"item" if ext=="json" else "row"} {i if ext=="json" else i+1}'
            if None in row: raise ValueError(f'{location}: extra CSV fields; expected one field per header')
            if any(v is None for v in row.values()): raise ValueError(f'{location}: missing CSV field; expected one field per header')
            if any(isinstance(v,(dict,list)) for v in row.values()): raise ValueError(f'{location}: fields must be scalar values')
            missing=[k for k in REQUIRED[source] if row.get(k) is None or str(row.get(k)).strip()=='']
            if missing: raise ValueError(f'{location}: missing required fields: {", ".join(sorted(missing))}')
            stamp=datetime.fromisoformat(str(row['timestamp']).replace('Z','+00:00'))
            if stamp.tzinfo is None: raise ValueError(f'Row {i}: timestamp requires timezone')
            for field in ('source_ip','destination_ip'):
                if row.get(field): ipaddress.ip_address(str(row[field]))
            if source=='network':
                if int(row['bytes'])<0: raise ValueError(f'Row {i}: negative bytes')
                if row['direction'] not in ('inbound','outbound'): raise ValueError(f'Row {i}: invalid direction')
            if source=='authentication' and row['status'] not in ('success','failed','logout'): raise ValueError(f'Row {i}: invalid authentication status')
            if source=='file_activity' and row.get('bytes_transferred') not in (None,'') and int(row['bytes_transferred'])<0: raise ValueError(f'{location}: bytes_transferred must be a nonnegative integer')
            if source=='file_activity' and row['operation'] not in ('open','read','write','copy','backup_started','backup_completed'): raise ValueError(f'Row {i}: invalid file operation')
            for field in ('source_known','sensitive','expected_transfer','expected_destination','expected_activity'):
                if field in row and row[field] not in (None,'') and str(row[field]).strip().lower() not in ('true','false'):
                    raise ValueError(f'{location}: {field} must be true or false')
            clean={str(k):str(v).strip() for k,v in row.items() if k is not None and v is not None}
            canonical={k:(v.lower() if k in ('source_known','sensitive','expected_transfer','expected_destination','expected_activity') else v) for k,v in clean.items()}
            canonical['timestamp']=stamp.astimezone(timezone.utc).isoformat()
            key=json.dumps(canonical,sort_keys=True)
            if clean['event_id'] in event_ids and event_ids[clean['event_id']] != key: raise ValueError(f'{location}: conflicting event_id {clean["event_id"]}')
            event_ids[clean['event_id']]=key
            if key in seen: continue
            seen.add(key)
            normalized.append({'timestamp_utc':stamp.astimezone(timezone.utc).isoformat(),'raw_reference':f'{"item" if ext=="json" else "row"}:{i+ (ext=="csv")}','details':clean})
        return normalized
    except (ValueError,UnicodeDecodeError,csv.Error,TypeError,OverflowError) as e:
        raise ValueError(f'Invalid evidence in {locals().get("location", filename)}: {e}') from e

def observations(events):
    out={}; by={s:[] for s in REQUIRED}
    for e in events: by[e['source_type']].append(e['details'])
    auth=by['authentication']
    if auth:
        unusual=any(r.get('status')=='success' and r.get('source_known','').lower()=='false' for r in auth)
        for success in [r for r in auth if r.get('status')=='success']:
            t=datetime.fromisoformat(success['timestamp'].replace('Z','+00:00'))
            failures=[r for r in auth if r.get('status')=='failed' and r['username']==success['username'] and r['hostname']==success['hostname'] and r.get('source_ip')==success.get('source_ip') and (not r.get('session_id') or not success.get('session_id') or r['session_id']==success['session_id']) and timedelta(0)<=t-datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))<=timedelta(minutes=RULES['authentication_window_minutes'])]
            unusual |= len(failures)>=RULES['authentication_failures']
        successes=[r for r in auth if r.get('status')=='success']
        groups={}
        for row in successes: groups.setdefault((row.get('username'),row.get('hostname'),row.get('source_ip')),[]).append(row)
        known=bool(successes) and all(r.get('source_known','').lower()=='true' for r in successes) and any(len(group)>=RULES.get('normal_auth_min_records',2) and (max(datetime.fromisoformat(r['timestamp'].replace('Z','+00:00')) for r in group)-min(datetime.fromisoformat(r['timestamp'].replace('Z','+00:00')) for r in group))>=timedelta(minutes=RULES.get('normal_auth_min_span_minutes',2)) for group in groups.values())
        out['authentication']='unusual_authentication' if unusual else 'normal_authentication' if known else 'unknown'
    net=by['network']
    if net:
        totals={}
        for r in net:
            if r['direction']=='outbound':
                key=(r['hostname'],r['source_ip'],r['destination_ip']); totals.setdefault(key,[]).append(r)
        unexpected=False
        for records in totals.values():
            for r in records:
                t=datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
                window=[a for a in records if timedelta(0)<=datetime.fromisoformat(a['timestamp'].replace('Z','+00:00'))-t<=timedelta(minutes=RULES['network_window_minutes'])]
                if sum(int(a['bytes']) for a in window)>=RULES['network_outbound_bytes'] and any(a.get('expected_transfer','').lower()=='false' or a.get('expected_destination','').lower()=='false' for a in window): unexpected=True
        expected=all(r.get('expected_transfer','').lower()=='true' for r in net)
        out['network']='unexpected_network_transfer' if unexpected else 'expected_network_activity' if expected else 'unknown'
    files=by['file_activity']
    if files:
        backup=any(r.get('operation')=='backup_completed' and r.get('job_id') and r.get('authorization_reference') and r.get('job_status','').lower()=='success' and r.get('destination_ip') and any(start.get('operation')=='backup_started' and start.get('job_id')==r['job_id'] and start.get('hostname')==r['hostname'] and start.get('file_name')==r['file_name'] and all(not start.get(k) or start.get(k)==r.get(k) for k in ('destination_ip','authorization_reference')) and timedelta(0)<=datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))-datetime.fromisoformat(start['timestamp'].replace('Z','+00:00'))<=timedelta(minutes=RULES.get('backup_job_window_minutes',30)) for start in files) and any(n['direction']=='outbound' and n['hostname']==r['hostname'] and n['destination_ip']==r['destination_ip'] and (not r.get('bytes_transferred') or int(n['bytes'])==int(r['bytes_transferred'])) and abs(datetime.fromisoformat(n['timestamp'].replace('Z','+00:00'))-datetime.fromisoformat(r['timestamp'].replace('Z','+00:00')))<=timedelta(minutes=5) for n in net) for r in files)
        interactive=any(r.get('sensitive','').lower()=='true' and r.get('access_type','').lower()=='interactive' and r.get('expected_activity','').lower()!='true' for r in files)
        documented=all(r.get('access_type') for r in files)
        out['file_activity']='unknown' if backup and interactive else 'corroborated_backup_execution' if backup else 'unusual_interactive_file_access' if interactive else 'other_documented_file_activity' if documented else 'unknown'
    for e in events:
        if e.get('conflicting_fields') or e.get('possible_duplicate_event_ids'): out[e['source_type']]='unknown'
    return out
