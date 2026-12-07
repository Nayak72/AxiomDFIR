import csv, io, json, ipaddress
from datetime import datetime, timezone, timedelta
from model import RULES

REQUIRED={'authentication':{'event_id','timestamp','username','hostname','source_ip','status'},'file_activity':{'event_id','timestamp','username','hostname','file_name','operation'},'network':{'event_id','timestamp','hostname','source_ip','destination_ip','bytes','direction'}}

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
        for i,row in enumerate(rows,1):
            missing=[k for k in REQUIRED[source] if row.get(k) is None or str(row.get(k)).strip()=='']
            if missing: raise ValueError(f'Row {i}: missing required fields: {", ".join(sorted(missing))}')
            stamp=datetime.fromisoformat(str(row['timestamp']).replace('Z','+00:00'))
            if stamp.tzinfo is None: raise ValueError(f'Row {i}: timestamp requires timezone')
            for field in ('source_ip','destination_ip'):
                if row.get(field): ipaddress.ip_address(str(row[field]))
            if source=='network':
                if int(row['bytes'])<0: raise ValueError(f'Row {i}: negative bytes')
                if row['direction'] not in ('inbound','outbound'): raise ValueError(f'Row {i}: invalid direction')
            if source=='authentication' and row['status'] not in ('success','failed','logout'): raise ValueError(f'Row {i}: invalid authentication status')
            if source=='file_activity' and row['operation'] not in ('open','read','write','copy','backup_started','backup_completed'): raise ValueError(f'Row {i}: invalid file operation')
            clean={str(k):str(v).strip() for k,v in row.items() if k is not None and v is not None}
            key=json.dumps(clean,sort_keys=True)
            if key in seen: continue
            seen.add(key)
            normalized.append({'timestamp_utc':stamp.astimezone(timezone.utc).isoformat(),'raw_reference':f'{"item" if ext=="json" else "row"}:{i+ (ext=="csv")}','details':clean})
        return normalized
    except (ValueError,UnicodeDecodeError,csv.Error,TypeError,OverflowError) as e:
        raise ValueError(f'Invalid evidence: {e}') from e

def observations(events):
    out={}; by={s:[] for s in REQUIRED}
    for e in events: by[e['source_type']].append(e['details'])
    auth=by['authentication']
    if auth:
        unusual=any(r.get('status')=='success' and r.get('source_known','').lower()=='false' for r in auth)
        for success in [r for r in auth if r.get('status')=='success']:
            t=datetime.fromisoformat(success['timestamp'].replace('Z','+00:00'))
            failures=[r for r in auth if r.get('status')=='failed' and r['username']==success['username'] and r['hostname']==success['hostname'] and timedelta(0)<=t-datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))<=timedelta(minutes=RULES['authentication_window_minutes'])]
            unusual |= len(failures)>=RULES['authentication_failures']
        known=all(r.get('source_known','').lower()=='true' for r in auth if r.get('status')=='success') and any(r.get('status')=='success' for r in auth)
        out['authentication']='unusual_authentication' if unusual else 'normal_authentication' if known else 'unknown'
    net=by['network']
    if net:
        totals={}
        for r in net:
            if r['direction']=='outbound':
                key=(r['hostname'],r['destination_ip']); totals.setdefault(key,[]).append(r)
        large=False
        for records in totals.values():
            for r in records:
                t=datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
                if sum(int(a['bytes']) for a in records if timedelta(0)<=datetime.fromisoformat(a['timestamp'].replace('Z','+00:00'))-t<=timedelta(minutes=RULES['network_window_minutes']))>=RULES['network_outbound_bytes']: large=True
        unexpected=large and any(r.get('expected_transfer','').lower()=='false' or r.get('expected_destination','').lower()=='false' for r in net)
        expected=all(r.get('expected_transfer','').lower()=='true' for r in net)
        out['network']='unexpected_network_transfer' if unexpected else 'expected_network_activity' if expected else 'unknown'
    files=by['file_activity']
    if files:
        backup=any(r.get('operation')=='backup_completed' and r.get('job_id') and r.get('authorization_reference') and r.get('job_status','').lower()=='success' and r.get('destination_ip') and any(n['hostname']==r['hostname'] and n['destination_ip']==r['destination_ip'] and abs(datetime.fromisoformat(n['timestamp'].replace('Z','+00:00'))-datetime.fromisoformat(r['timestamp'].replace('Z','+00:00')))<=timedelta(minutes=5) for n in net) for r in files)
        interactive=any(r.get('sensitive','').lower()=='true' and r.get('access_type','').lower()=='interactive' for r in files)
        documented=all(r.get('access_type') for r in files)
        out['file_activity']='unknown' if backup and interactive else 'corroborated_backup_execution' if backup else 'unusual_interactive_file_access' if interactive else 'other_documented_file_activity' if documented else 'unknown'
    return out
