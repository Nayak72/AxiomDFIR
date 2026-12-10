"""Explain categorical observations with the records that triggered each rule."""
from datetime import datetime, timedelta
from parsing import observations
from model import RULES

def stamp(record): return datetime.fromisoformat(record['details']['timestamp'].replace('Z','+00:00'))
def refs(records):
 return [ref for event in records for ref in event.get('source_references',[{'evidence_id':event.get('evidence_id'),'event_id':event.get('id'),'raw_reference':event.get('raw_reference')}])]

def extract_findings(events):
 outcomes=observations(events); findings=[]
 for source,outcome in outcomes.items():
  group=[e for e in events if e['source_type']==source]; used=[]; description='No sufficiently supported source-level outcome could be determined.'; rule=source.upper()+'-UNKNOWN'; limitations=[]
  if source=='authentication' and outcome=='unusual_authentication':
   for success in (e for e in group if e['details'].get('status')=='success'):
    d=success['details']; failures=[e for e in group if e['details'].get('status')=='failed' and all(e['details'].get(k)==d.get(k) for k in ('username','hostname','source_ip')) and (not e['details'].get('session_id') or not d.get('session_id') or e['details']['session_id']==d['session_id']) and timedelta(0)<=stamp(success)-stamp(e)<=timedelta(minutes=RULES['authentication_window_minutes'])]
    if len(failures)>=RULES['authentication_failures']:
     used=failures[:RULES['authentication_failures']]+[success]; description='Repeated failures followed by a successful login from the same account, host and source.'; rule='AUTH-001'; break
    if d.get('source_known','').lower()=='false': used=[success]; description='Successful login from a source marked unfamiliar in the supplied baseline.'; rule='AUTH-002'; break
   limitations.append('A successful login or unfamiliar source alone does not establish compromise.')
  elif source=='network' and outcome=='unexpected_network_transfer':
   for start in group:
    d=start['details']
    if d['direction']!='outbound': continue
    window=[e for e in group if e['details']['direction']=='outbound' and all(e['details'].get(k)==d.get(k) for k in ('hostname','source_ip','destination_ip')) and timedelta(0)<=stamp(e)-stamp(start)<=timedelta(minutes=RULES['network_window_minutes'])]
    if sum(int(e['details']['bytes']) for e in window)>=RULES['network_outbound_bytes'] and any(e['details'].get('expected_transfer','').lower()=='false' or e['details'].get('expected_destination','').lower()=='false' for e in window): used=window; break
   description='A correlated outbound transfer exceeded the laboratory threshold and was marked unexpected.'; rule='NET-001'; limitations.append('A large transfer does not prove data exfiltration.')
  elif source=='file_activity' and outcome=='corroborated_backup_execution':
   network=[e for e in events if e['source_type']=='network' and e['details'].get('direction')=='outbound']
   for item in group:
    d=item['details']
    if d.get('operation')=='backup_completed' and d.get('job_id') and d.get('authorization_reference') and d.get('job_status','').lower()=='success' and d.get('destination_ip'):
     matching=[n for n in network if n['details'].get('hostname')==d.get('hostname') and n['details'].get('destination_ip')==d.get('destination_ip') and (not d.get('bytes_transferred') or int(n['details']['bytes'])==int(d['bytes_transferred'])) and abs(stamp(n)-stamp(item))<=timedelta(minutes=5)]
     starts=[start for start in group if start['details'].get('operation')=='backup_started' and all(start['details'].get(k)==d.get(k) for k in ('job_id','hostname','file_name')) and all(not start['details'].get(k) or start['details'].get(k)==d.get(k) for k in ('destination_ip','authorization_reference')) and timedelta(0)<=stamp(item)-stamp(start)<=timedelta(minutes=RULES.get('backup_job_window_minutes',30))]
     if matching and starts: used=[starts[0],item,matching[0]]; break
   description='A documented completed backup matches a network record by host, destination and time.'; rule='FILE-001'; limitations+=['Authorization documentation is not independently authenticated.','This finding reuses network evidence; independence is approximate.']
  elif source=='file_activity' and outcome=='unusual_interactive_file_access':
   used=[e for e in group if e['details'].get('sensitive','').lower()=='true' and e['details'].get('access_type','').lower()=='interactive' and e['details'].get('expected_activity','').lower()!='true'][:1]
   description='Interactive access to a designated sensitive file was not marked expected.'; rule='FILE-002'; limitations.append('This laboratory rule does not establish intent or unauthorized access.')
  else:
   used=group; description='The available source records and their documented baseline produce the displayed categorical outcome.'; rule=source.upper()+'-BASELINE'; limitations.append('Source documentation and baseline completeness are not independently verified.')
   if any(e.get('possible_duplicate_event_ids') for e in group): limitations.append('Potential duplicate records with different identifiers require human review.')
  if not used: used=group
  references=refs(used)
  findings.append({'finding_id':'FND-'+source.upper(),'source_type':source,'outcome':outcome,'title':outcome.replace('_',' ').title(),'description':description,'rule_id':rule,'status':'unknown' if outcome=='unknown' else 'observed','evidence_ids':sorted({r['evidence_id'] for r in references if r.get('evidence_id')}),'event_ids':[r['event_id'] for r in references if r.get('event_id')],'source_references':references,'limitations':limitations})
 return findings
