import hashlib, io, json, os, shutil, uuid, math, ipaddress
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from database import ROOT,connect,init
from parsing import parse,observations,event_fingerprint
from reporting import make_report
from findings import extract_findings
from model import HYPOTHESES,MODEL,COSTS,RULES,evaluate_hypotheses,entropy,rank_sources,calculation_steps

init(); app=FastAPI(title='AxiomDFIR',version='1.0')
@app.exception_handler(RequestValidationError)
async def validation_error_handler(request, exc):
 fields=[{'location':list(e['loc']),'message':e['msg'],'type':e['type']} for e in exc.errors()]
 return JSONResponse(status_code=422,content={'detail':{'code':'VALIDATION_ERROR','message':'Request validation failed','fields':fields}})
app.add_middleware(CORSMiddleware,allow_origins=os.environ.get('AXIOM_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_methods=['*'],allow_headers=['*'])
DATA=Path(__file__).resolve().parents[1]/'datasets'
MAX=int(os.environ.get('AXIOM_MAX_UPLOAD_BYTES','5242880'))
def uid(): return str(uuid.uuid4())
def now(): return datetime.now(timezone.utc).isoformat()
def fail(message,status=400): raise HTTPException(status_code=status,detail={'code':'INVALID_REQUEST','message':message,'fields':[]})
def getcase(case_id):
 with connect() as c: row=c.execute('SELECT * FROM cases WHERE id=?',(case_id,)).fetchone()
 if not row: fail('Case not found',404)
 d=dict(row); d['case_metadata']=json.loads(d.get('case_metadata') or '{}'); d['sources']=json.loads(d['sources']); d['review']=json.loads(d['review']) if d['review'] else None; d['response']=json.loads(d['response']) if d['response'] else None; return d
def getev(eid):
 with connect() as c: row=c.execute('SELECT * FROM evidence WHERE id=?',(eid,)).fetchone()
 if not row: fail('Evidence not found',404)
 d=dict(row); d['metadata']=json.loads(d['metadata']); return d
def public(e):
 e=dict(e); e.pop('stored_filename',None); return e
def path(e): return ROOT/'evidence'/e['case_id']/e['id']/e['stored_filename']
def custody(c,eid,action,details='',actor='system'):
 c.execute('INSERT INTO custody_history VALUES(?,?,?,?,?,?)',(uid(),eid,action,actor,now(),details))
def mark_stale(c,case_id,reason):
 row=c.execute('SELECT review,response FROM cases WHERE id=?',(case_id,)).fetchone()
 if not row: return
 values=[]
 for field in ('review','response'):
  obj=json.loads(row[field]) if row[field] else None
  if obj: obj.update({'fresh':False,'stale_reason':reason})
  values.append(json.dumps(obj) if obj else None)
 c.execute('UPDATE cases SET review=?,response=? WHERE id=?',(*values,case_id))
def verify(eid, record=True):
 e=getev(eid); p=path(e); h=hashlib.sha256()
 try:
  with p.open('rb') as f:
   for chunk in iter(lambda:f.read(65536),b''): h.update(chunk)
  status='VERIFIED' if h.hexdigest()==e['sha256'] else 'HASH_MISMATCH'
 except FileNotFoundError: status='MISSING'
 except OSError: status='READ_ERROR'
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  current=c.execute('SELECT integrity_status FROM evidence WHERE id=?',(eid,)).fetchone()
  if not current: fail('Evidence not found',404)
  changed=status!=current['integrity_status']
  c.execute('UPDATE evidence SET integrity_status=?,current_sha256=?,verified_at=? WHERE id=?',(status,h.hexdigest() if status in ('VERIFIED','HASH_MISMATCH') else None,now(),eid))
  if record or changed: custody(c,eid,'INTEGRITY_VERIFIED' if status=='VERIFIED' else 'INTEGRITY_FAILED',status)
  if changed: mark_stale(c,e['case_id'],'Evidence integrity changed')
 return status

def verify_case(case_id):
 getcase(case_id)
 with connect() as c: ids=[row['id'] for row in c.execute('SELECT id FROM evidence WHERE case_id=?',(case_id,))]
 for eid in ids: verify(eid,record=False)

def upload(case_id,source,filename,data,meta):
 getcase(case_id)
 if len(data)>MAX: fail('File exceeds upload size limit',413)
 try: rows=parse(data,source,filename)
 except ValueError as e: fail(str(e))
 digest=hashlib.sha256(data).hexdigest()
 with connect() as c:
  dup=c.execute('SELECT id FROM evidence WHERE case_id=? AND sha256=?',(case_id,digest)).fetchone()
 if dup: return {'duplicate':True,'existing_evidence_id':dup['id']}
 eid=uid(); folder=ROOT/'evidence'/case_id/eid; folder.mkdir(parents=True); stored='original.bin'; target=folder/stored
 try:
  target.write_bytes(data)
  with connect() as c:
   c.execute('INSERT INTO evidence(id,case_id,original_filename,stored_filename,source_type,metadata,sha256,integrity_status,uploaded_at,file_size,current_sha256,verified_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(eid,case_id,Path(filename).name,stored,source,json.dumps(meta),digest,'VERIFIED',now(),len(data),digest,now()))
   custody(c,eid,'EVIDENCE_REGISTERED',actor=meta.get('collector','unknown')); custody(c,eid,'HASH_CALCULATED',digest); custody(c,eid,'ANALYSIS_STARTED')
   for row in rows: c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',(uid(),case_id,eid,source,row['timestamp_utc'],row['raw_reference'],json.dumps(row['details'])))
   custody(c,eid,'ANALYSIS_COMPLETED',f'{len(rows)} records'); mark_stale(c,case_id,'New evidence registered')
 except Exception:
  shutil.rmtree(folder,ignore_errors=True); raise
 return public(getev(eid))
def events(case_id,valid_only=True):
 getcase(case_id)
 with connect() as c:
  rows=c.execute('SELECT events.*, evidence.integrity_status FROM events JOIN evidence ON evidence.id=events.evidence_id WHERE events.case_id=? ORDER BY timestamp_utc,id',(case_id,)).fetchall()
 result=[]; seen={}
 for r in rows:
  e=dict(r); e['details']=json.loads(e['details']); e['valid']=e['integrity_status']=='VERIFIED'
  if valid_only and not e['valid']: continue
  key=event_fingerprint(e['source_type'],e['details'],e['timestamp_utc'])+(e['valid'],)
  ref={'evidence_id':e['evidence_id'],'event_id':e['id'],'raw_reference':e['raw_reference'],'valid':e['valid']}
  if key in seen:
   existing=seen[key]; existing['source_references'].append(ref)
   for field in ('source_known','expected_transfer','expected_destination','expected_activity','sensitive','access_type','authorization_reference','job_status'):
    old=str(existing['details'].get(field,'')).strip().lower(); new=str(e['details'].get(field,'')).strip().lower()
    if old and new and old!=new: existing.setdefault('conflicting_fields',[]).append(field)
    elif not old and new: existing['details'][field]=e['details'][field]
   continue
  d=e['details']; subtype=d.get('status') if e['source_type']=='authentication' else d.get('operation') if e['source_type']=='file_activity' else d.get('direction')
  e.update({'event_id':e['id'],'original_timestamp':d.get('timestamp'),'event_type':f"{e['source_type']}_{subtype or 'unknown'}",'hostname':d.get('hostname'),'username':d.get('username'),'source_ip':d.get('source_ip'),'destination_ip':d.get('destination_ip'),'description':f"Recorded {e['source_type'].replace('_',' ')}: {subtype or 'unknown'}"})
  e['source_references']=[ref]; seen[key]=e; result.append(e)
 # Different event IDs with the same category, time and core fields may be
 # re-exports or distinct events. Preserve both and abstain from certainty.
 candidates={}
 for key,event in seen.items(): candidates.setdefault(key[:2]+key[3:],[]).append(event)
 for group in candidates.values():
  if len(group)>1:
   for item in group: item['possible_duplicate_event_ids']=[other['id'] for other in group if other is not item]
 return result
def scoped_events(items, scope):
 result=[]
 for e in items:
  d=e['details']; relevant=True; matched=False
  for field,key in (('target_hostname','hostname'),('account','username'),('destination_ip','destination_ip')):
   wanted=scope.get(field)
   if wanted and d.get(key):
    if str(d[key]).casefold()!=str(wanted).casefold(): relevant=False
    else: matched=True
  t=e['timestamp_utc']
  if scope.get('start_time') and t<scope['start_time']: relevant=False
  if scope.get('end_time') and t>scope['end_time']: relevant=False
  has_entities=any(scope.get(f) for f in ('target_hostname','account','destination_ip'))
  if relevant and (not has_entities or matched): result.append(e)
 return result

def assess(case_id,save=True,check_integrity=False):
 case=getcase(case_id)
 with connect() as c: ev=[dict(x) for x in c.execute('SELECT * FROM evidence WHERE case_id=?',(case_id,)).fetchall()]
 if check_integrity:
  for e in ev: verify(e['id'],record=False)
 case=getcase(case_id); all_events=events(case_id); es=scoped_events(all_events,case['case_metadata'].get('scope',{})); obs=observations(es); p=evaluate_hypotheses(obs)
 sources=case['sources']
 for source in sources: sources[source]['examined']=any(e['source_type']==source and e['integrity_status']=='VERIFIED' for e in [getev(x['id']) for x in ev])
 ranks=rank_sources(p,sources,case['case_metadata'].get('cost_aware',True)); informative=sum(x!='unknown' for x in obs.values()); tied=[HYPOTHESES[i] for i,v in enumerate(p) if math.isclose(v,max(p),abs_tol=1e-9)]; lead=tied[0] if informative and len(tied)==1 else None
 invalid=any(getev(e['id'])['integrity_status']!='VERIFIED' for e in ev)
 matrix=[]
 for source,outcome in obs.items():
  if outcome not in MODEL[source]: continue
  likelihood=MODEL[source][outcome]; favored=[HYPOTHESES[i] for i,v in enumerate(likelihood) if math.isclose(v,max(likelihood),abs_tol=1e-9)]
  matrix.append({'source':source,'outcome':outcome,'likelihoods':dict(zip(HYPOTHESES,likelihood)),'favored_hypothesis':favored[0] if len(favored)==1 else None,'favored_hypotheses':favored,'contradiction':bool(lead and max(likelihood)>RULES['contradiction_likelihood_ratio']*likelihood[HYPOTHESES.index(lead)])})
 informative=sum(x!='unknown' for x in obs.values()); contradiction=any(m['contradiction'] for m in matrix)
 needs_corroboration=obs.get('network')=='unexpected_network_transfer' and any(x['source_type']=='file_activity' for x in ranks)
 risk_checkpoint=any((x['potential_contradiction_risk'] or 0)>=RULES['contradiction_risk_threshold'] for x in ranks)
 sufficient=max(p)>=RULES['support_threshold'] and informative>=2 and not invalid and not contradiction
 status='PENDING_CORROBORATION' if sufficient and (needs_corroboration or risk_checkpoint) else 'READY_FOR_REVIEW' if sufficient else ('ADDITIONAL_EVIDENCE_REQUIRED' if ranks else 'INCONCLUSIVE') if ev else 'NOT_STARTED'
 findings=extract_findings(es)
 result={'calculation_steps':calculation_steps(obs),'observations':obs,'checkpoint':{'potential_contradiction_risk':max(((r['potential_contradiction_risk'] or 0) for r in ranks),default=0) if lead else None,'file_corroboration_pending':needs_corroboration,'risk_threshold':RULES['contradiction_risk_threshold']},'findings':findings,'leading_hypotheses':tied if informative else [],'out_of_scope_count':len(all_events)-len(es),'posterior':dict(zip(HYPOTHESES,p)),'entropy_bits':entropy(p),'leading_hypothesis':lead,'status':status,'recommendations':ranks,'matrix':matrix,'integrity_warning':invalid,'limitations':['Illustrative, uncalibrated likelihoods; support is not a probability of guilt.','Conditional independence is assumed; backup corroboration can reuse network evidence.','A matching hash does not establish truth or lawful acquisition.']}
 sig=hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()
 if save:
  with connect() as c:
   last=c.execute('SELECT signature FROM investigation_results WHERE case_id=? ORDER BY rowid DESC LIMIT 1',(case_id,)).fetchone()
   if not last or last['signature']!=sig: c.execute('INSERT INTO investigation_results VALUES(?,?,?,?,?)',(uid(),case_id,sig,now(),json.dumps(result)))
 return result
def validate_scope(scope):
 if not isinstance(scope,dict): fail('Scope must be an object')
 allowed={'target_hostname','account','destination_ip','start_time','end_time'}
 if any(k not in allowed for k in scope): fail('Unsupported scope field')
 result={}
 for key,value in scope.items():
  if value is None or value=='': continue
  if not isinstance(value,str): fail(f'{key} must be text')
  value=value.strip()
  if key=='destination_ip':
   try: value=str(ipaddress.ip_address(value))
   except ValueError: fail('Destination IP must be a valid IP address')
  if key in ('start_time','end_time'):
   try:
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None: raise ValueError()
    value=dt.astimezone(timezone.utc).isoformat()
   except ValueError: fail(f'{key} must be an ISO 8601 timestamp with timezone')
  result[key]=value
 if result.get('start_time') and result.get('end_time') and result['start_time']>result['end_time']: fail('Scope start time must precede end time')
 return result
class CaseIn(BaseModel):
 name:str=Field(min_length=1,max_length=200); description:str=''; investigator:str=''; severity:str='medium'; scope:dict=Field(default_factory=dict)
class CasePatch(BaseModel):
 name:str|None=None; description:str|None=None; investigator:str|None=None; severity:str|None=None; scope:dict|None=None; cost_aware:bool|None=None
class DemoIn(BaseModel): scenario_id:str
class ReleaseIn(BaseModel): source_type:str
class ReviewIn(BaseModel):
 conclusion:str; notes:str=''; disagreement_justification:str=''; contradiction_acknowledgment:str=''; supporting_evidence_ids:list[str]=Field(default_factory=list)
class ResponseChecklistIn(BaseModel):
 index:int=Field(ge=0); status:str; notes:str=''
class ResponseIn(BaseModel): severity:str='medium'; ongoing_harm:bool=False; volatile_evidence_available:bool=False; notes:str=Field(default='',max_length=4000)

def newcase(name,description='',scenario=None,sources=None,metadata=None):
 cid=uid(); sources=sources or {s:{'available':True,'authorized':True,'cost':cost} for s,cost in COSTS.items()}
 with connect() as c: c.execute('INSERT INTO cases(id,name,description,created_at,scenario,sources,review,response,case_metadata) VALUES(?,?,?,?,?,?,NULL,NULL,?)',(cid,name,description,now(),scenario,json.dumps(sources),json.dumps(metadata or {})))
 return getcase(cid)
@app.get('/api/health')
def health(): return {'status':'ok','database':'available','model_version':'1.0.0'}
@app.post('/api/cases',status_code=201)
def create_case(body:CaseIn):
 if body.severity not in ('low','medium','high'): fail('Invalid severity')
 return newcase(body.name,body.description,metadata={'investigator':body.investigator,'severity':body.severity,'scope':validate_scope(body.scope)})
@app.get('/api/cases')
def list_cases():
 with connect() as c: ids=[x['id'] for x in c.execute('SELECT id FROM cases ORDER BY created_at DESC')]
 for i in ids: verify_case(i)
 return [getcase(i) for i in ids]
@app.get('/api/cases/{cid}')
def case(cid:str):
 verify_case(cid); return getcase(cid)
@app.patch('/api/cases/{cid}')
def update_case(cid:str,body:CasePatch):
 case=getcase(cid); changes=body.model_dump(exclude_unset=True); meta=case['case_metadata']
 if changes.get('severity') is not None and changes['severity'] not in ('low','medium','high'): fail('Invalid severity')
 if changes.get('scope') is not None: changes['scope']=validate_scope(changes['scope'])
 for field in ('investigator','severity','scope','cost_aware'):
  if field in changes and changes[field] is not None: meta[field]=changes[field]
 with connect() as c:
  c.execute('UPDATE cases SET name=?,description=?,case_metadata=? WHERE id=?',(changes.get('name') or case['name'],changes.get('description') if changes.get('description') is not None else case['description'],json.dumps(meta),cid))
  if 'scope' in changes or 'cost_aware' in changes: mark_stale(c,cid,'Case scope or ranking settings changed')
 return getcase(cid)
@app.get('/api/cases/{cid}/summary')
def summary(cid:str):
 result=assess(cid,check_integrity=True)
 return {'case':getcase(cid),'evidence_count':len(list_evidence(cid)),'event_count':len(events(cid)),'investigation':result}
@app.get('/api/cases/{cid}/evidence')
def list_evidence(cid:str):
 verify_case(cid)
 with connect() as c: ids=[x['id'] for x in c.execute('SELECT id FROM evidence WHERE case_id=? ORDER BY uploaded_at',(cid,))]
 return [public(getev(i)) for i in ids]
@app.post('/api/cases/{cid}/evidence')
async def add_evidence(cid:str,file:UploadFile=File(...),source_type:str=Form(...),source_description:str=Form(...),collector:str=Form(...),acquisition_method:str=Form(...),acquired_at:str=Form(...),authorized:bool=Form(...),synthetic:bool=Form(False),provenance_notes:str=Form('')):
 if not authorized: fail('Collection must be authorized')
 if not all([source_description.strip(),collector.strip(),acquisition_method.strip(),acquired_at.strip()]): fail('Complete acquisition metadata is required')
 try:
  stamp=datetime.fromisoformat(acquired_at.replace('Z','+00:00'))
  if not stamp.tzinfo: raise ValueError()
 except ValueError: fail('Acquisition timestamp requires a timezone')
 data=await file.read(MAX+1)
 result=upload(cid,source_type,file.filename or '',data,{'source_description':source_description,'collector':collector,'acquisition_method':acquisition_method,'acquired_at':acquired_at,'authorized':authorized,'synthetic':synthetic,'provenance_notes':provenance_notes})
 assess(cid)
 return result
@app.get('/api/evidence/{eid}')
def evidence(eid:str):
 verify(eid,record=False); return public(getev(eid))
@app.post('/api/evidence/{eid}/verify')
def verify_endpoint(eid:str):
 status=verify(eid); result=assess(getev(eid)['case_id']); return {'integrity_status':status,'investigation':result}
@app.get('/api/evidence/{eid}/custody')
def history_custody(eid:str):
 getev(eid)
 with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM custody_history WHERE evidence_id=? ORDER BY rowid',(eid,))]
@app.get('/api/evidence/{eid}/events')
def evidence_events(eid:str):
 e=getev(eid); verify_case(e['case_id']); return [x for x in events(e['case_id'],False) if any(ref['evidence_id']==eid for ref in x['source_references'])]
@app.get('/api/cases/{cid}/timeline')
def timeline(cid:str):
 assess(cid,check_integrity=True); rows=events(cid,False); scope=getcase(cid)['case_metadata'].get('scope',{})
 for row in rows: row['in_scope']=bool(scoped_events([row],scope))
 return rows
@app.get('/api/cases/{cid}/graph')
def graph(cid:str):
 assess(cid,check_integrity=True); es=events(cid); inventory={e['id']:e for e in list_evidence(cid)}; nodes={}; edges=[]
 fields=('hostname','username','source_ip','destination_ip','session_id','file_name','job_id')
 for e in es:
  eid=e['id']; nodes[eid]={'id':eid,'label':e['details'].get('event_id',eid),'kind':'event','source_type':e['source_type'],'timestamp_utc':e['timestamp_utc']}
  for key in fields:
   val=e['details'].get(key)
   if val:
    # A session or job ID is scoped to its recorded host to avoid implying cross-host identity.
    context=e['details'].get('hostname','') if key in ('session_id','job_id','file_name') else ''
    target=f'{key}:{context}:{val}'; nodes[target]={'id':target,'label':val,'kind':key,'hostname':context or None}; edges.append({'id':f'{eid}:{target}','source':eid,'target':target,'label':'recorded '+key,'relationship_type':'observed','evidence_ids':sorted({r['evidence_id'] for r in e['source_references'] if r['valid']})})
  if e['source_type']=='authentication' and e['details'].get('status')=='success' and e['details'].get('username') and e['details'].get('hostname'):
   username='username::'+e['details']['username']; host='hostname::'+e['details']['hostname']
   refs=sorted({ref['evidence_id'] for ref in e['source_references'] if ref['valid']})
   if refs: edges.append({'id':f'inferred:{eid}','source':username,'target':host,'label':'account associated with host','relationship_type':'inferred_association','evidence_ids':refs,'event_ids':[eid]})
  for ref in e['source_references']:
   item=inventory.get(ref['evidence_id'])
   if item and item['integrity_status']=='VERIFIED':
    target='evidence:'+item['id']; nodes[target]={'id':target,'label':item['original_filename'],'kind':'evidence','evidence_id':item['id']}
    edges.append({'id':f'{eid}:{target}','source':eid,'target':target,'label':'source evidence','relationship_type':'observed','evidence_ids':[item['id']]})
 return {'nodes':list(nodes.values()),'edges':edges,'note':'Recorded associations are not proof of causation.'}
@app.post('/api/cases/{cid}/investigate')
def investigate(cid:str): return assess(cid,check_integrity=True)
@app.get('/api/cases/{cid}/investigation')
def current_investigation(cid:str): return assess(cid,save=False,check_integrity=True)
@app.get('/api/cases/{cid}/history')
def investigation_history(cid:str):
 getcase(cid)
 with connect() as c: return [{'timestamp':r['timestamp'],'result':json.loads(r['result'])} for r in c.execute('SELECT * FROM investigation_results WHERE case_id=? ORDER BY rowid',(cid,))]
@app.patch('/api/cases/{cid}/sources')
def source_settings(cid:str,body:dict):
 case=getcase(cid); sources=case['sources']
 for key,value in body.items():
  if key not in sources or not isinstance(value,dict): fail('Invalid source')
  for field in ('available','authorized','cost'):
   if field in value: sources[key][field]=value[field]
  if not isinstance(sources[key].get('available'),bool) or not isinstance(sources[key].get('authorized'),bool) or not isinstance(sources[key].get('cost'),(float,int)) or not 0<=sources[key]['cost']<=10000: fail('Invalid source configuration')
 with connect() as c: c.execute('UPDATE cases SET sources=? WHERE id=?',(json.dumps(sources),cid)); mark_stale(c,cid,'Source settings changed')
 return assess(cid)
@app.post('/api/cases/{cid}/review')
def review(cid:str,body:ReviewIn):
 result=assess(cid,check_integrity=True); case=getcase(cid)
 if body.conclusion not in (*HYPOTHESES,'inconclusive'): fail('Unsupported conclusion')
 if not body.notes.strip(): fail('Review notes are required')
 valid_ids={e['id'] for e in list_evidence(cid) if e['integrity_status']=='VERIFIED'}
 if not set(body.supporting_evidence_ids)<=valid_ids: fail('Supporting evidence must belong to this case and pass integrity verification')
 disagree=body.conclusion!='inconclusive' and body.conclusion!=result['leading_hypothesis']
 if disagree and not body.disagreement_justification.strip(): fail('Explain any disagreement with the model')
 if body.conclusion!='inconclusive':
  if result['status']!='READY_FOR_REVIEW': fail('A supported conclusion requires sufficient reviewed evidence; record an inconclusive review instead')
  if not body.supporting_evidence_ids: fail('A supported conclusion requires a verified evidence reference')
  relevant_ids={eid for finding in result['findings'] for eid in finding['evidence_ids']}
  if not set(body.supporting_evidence_ids)<=relevant_ids: fail('Supporting evidence must be relevant to the current case scope')
 if body.contradiction_acknowledgment and not any(x['contradiction'] for x in result['matrix']): fail('No current contradiction exists to acknowledge')
 record={'conclusion':body.conclusion,'notes':body.notes,'disagreement_justification':body.disagreement_justification,'contradiction_acknowledgment':body.contradiction_acknowledgment,'supporting_evidence_ids':body.supporting_evidence_ids,'timestamp':now(),'assessment':result,'fresh':True}
 meta=case['case_metadata']; history=meta.get('review_history',[])
 if case['review']: history.append(case['review'])
 meta['review_history']=history
 with connect() as c: c.execute('UPDATE cases SET review=?,case_metadata=? WHERE id=?',(json.dumps(record),json.dumps(meta),cid))
 return getcase(cid)['review']
@app.post('/api/cases/{cid}/response')
def response(cid:str,body:ResponseIn):
 if body.severity not in ('low','medium','high'): fail('Invalid severity')
 result=assess(cid,check_integrity=True)
 priority='Urgent containment' if body.ongoing_harm else 'Expedited response review' if body.severity=='high' else 'Evidence preservation' if body.volatile_evidence_available else 'Further investigation'
 guidance={'account_compromise':'Preserve authentication and session records; review sessions and consider authorized account protection.', 'insider_misuse':'Preserve file activity; escalate to the authorized team and avoid unsupported accusations.', 'authorized_backup':'Verify the backup authorization, execution records, destination and scope.'}
 specific=guidance.get(result['leading_hypothesis']) if result['status']=='READY_FOR_REVIEW' else None
 evidence_ids=sorted({eid for f in result['findings'] for eid in f['evidence_ids']})
 details=[
  {'category':'Immediate priority','action':'Stop ongoing harm through authorized containment; preserve accessible evidence in parallel.' if body.ongoing_harm else 'Review urgency and authorize any necessary containment.','reason':'Ongoing harm takes precedence over evidence collection.' if body.ongoing_harm else 'The investigator must decide whether containment is necessary.','evidence_impact':'Disruptive actions can alter volatile evidence.'},
  {'category':'Evidence preservation','action':'Preserve available records and document handling.','reason':'Evidence must remain available for later review.','evidence_impact':'Use authorized methods and preserve originals.'},
  {'category':'Containment','action':'Plan proportionate, authorized containment appropriate to the observed risk.','reason':'Limit harm while accounting for possible evidence loss.','evidence_impact':'Containment may terminate sessions or alter volatile state.'},
  {'category':'Further investigation','action':specific or 'Review missing and contradictory evidence; avoid unsupported attribution.','reason':'Current findings require human evaluation.','evidence_impact':'Collect only authorized and relevant evidence.'},
  {'category':'Eradication guidance','action':'After authorized analysis, review the cause and consider appropriate remediation.','reason':'Prevent recurrence after evidence and risk are assessed.','evidence_impact':'Changes may alter artifacts; document them before proceeding.'},
  {'category':'Recovery verification','action':'Verify recovery with the authorized team and document the outcome.','reason':'Confirm that normal operation can safely resume.','evidence_impact':'Retain relevant records for follow-up.'}]
 for item in details: item.update({'related_evidence_ids':evidence_ids,'human_review_required':True})
 plan={'generated_at':now(),'priority':priority,'actions':[x['action'] for x in details],'action_details':details,'warnings':['Evidence integrity issue requires review.'] if result['integrity_warning'] else [],'advisory_only':True,'fresh':True,'inputs':body.model_dump()}
 with connect() as c:
  case=getcase(cid); meta=case['case_metadata']; history=meta.setdefault('response_activity',[])
  history.append({'timestamp':plan['generated_at'],'kind':'Response plan generated','description':priority})
  c.execute('UPDATE cases SET response=?,case_metadata=? WHERE id=?',(json.dumps(plan),json.dumps(meta),cid))
 return plan
@app.patch('/api/cases/{cid}/response')
def update_response_checklist(cid:str,body:ResponseChecklistIn):
 case=getcase(cid); plan=case['response']
 if not plan: fail('Generate a response plan first')
 if body.status not in ('pending','reviewed','recommended','recorded_completed'): fail('Invalid checklist status')
 if body.index>=len(plan.get('actions',[])): fail('Invalid action index')
 checklist=plan.setdefault('checklist',{})
 checklist[str(body.index)]={'status':body.status,'notes':body.notes,'updated_at':now()}
 meta=case['case_metadata']; meta.setdefault('response_activity',[]).append({'timestamp':checklist[str(body.index)]['updated_at'],'kind':'Response checklist updated','description':f'Action {body.index+1}: {body.status}'})
 with connect() as c: c.execute('UPDATE cases SET response=?,case_metadata=? WHERE id=?',(json.dumps(plan),json.dumps(meta),cid))
 return plan
@app.get('/api/cases/{cid}/response')
def get_response(cid:str):
 verify_case(cid); return getcase(cid)['response']
@app.get('/api/cases/{cid}/report')
def report(cid:str, report_type:str='detailed', preview:bool=False):
 if report_type not in ('summary','detailed'): fail('Report type must be summary or detailed')
 result=assess(cid,check_integrity=True); case=getcase(cid); evidence=list_evidence(cid); timeline=events(cid,False); history=investigation_history(cid)
 with connect() as c:
  custody_rows=[dict(r) for r in c.execute('SELECT custody_history.* FROM custody_history JOIN evidence ON evidence.id=custody_history.evidence_id WHERE evidence.case_id=? ORDER BY custody_history.rowid',(cid,))]
 buf=make_report(case,result,evidence,timeline,history,custody_rows,now(),report_type=='detailed')
 if not preview:
  with connect() as c:
   for e in evidence: custody(c,e['id'],'REPORT_EXPORTED')
 disposition='inline' if preview else 'attachment'
 return StreamingResponse(buf,media_type='application/pdf',headers={'Content-Disposition':f'{disposition}; filename="axiomdfir-{report_type}.pdf"'})

def manifests(root=DATA):
 return [json.loads(p.read_text()) for p in sorted(root.glob('*/manifest.json'))]
def fixture(scenario,source,root=DATA):
 folder=root/scenario
 for ext in ('csv','json'):
  p=folder/f'{source}.{ext}'
  if p.is_file(): return p
 fail('Source unavailable',404)
def demo_release(cid,source):
 case=getcase(cid)
 if not case['scenario'] or case['scenario'] not in {x['scenario_id'] for x in manifests()}: fail('Not a demo case')
 if source not in COSTS or not case['sources'][source]['available'] or not case['sources'][source]['authorized']: fail('Source is unavailable or unauthorized')
 f=fixture(case['scenario'],source)
 result=upload(cid,source,f.name,f.read_bytes(),{'source_description':'Synthetic laboratory fixture','collector':'Demo investigator','acquisition_method':'Controlled fixture','acquired_at':now(),'authorized':True,'synthetic':True,'provenance_notes':'Synthetic demonstration data'})
 assess(cid); return result
@app.get('/api/demo/scenarios')
def scenarios(): return manifests()
@app.post('/api/demo/load')
def load_demo(body:DemoIn):
 manifest=next((m for m in manifests() if m['scenario_id']==body.scenario_id),None)
 if not manifest: fail('Scenario not found',404)
 sources={s:{'available':manifest['available_sources'][s],'authorized':True,'cost':COSTS[s]} for s in COSTS}
 case=newcase('Demo: '+manifest['display_name'],'Synthetic controlled scenario',body.scenario_id,sources); demo_release(case['id'],'network'); return getcase(case['id'])
@app.post('/api/demo/{cid}/release-evidence')
def release(cid:str,body:ReleaseIn): return demo_release(cid,body.source_type)
@app.post('/api/demo/{cid}/reset')
def reset(cid:str):
 case=getcase(cid)
 if case['scenario'] not in {x['scenario_id'] for x in manifests()}: fail('Only a designated demo case can be reset')
 manifest=next(x for x in manifests() if x['scenario_id']==case['scenario'])
 sources={source:{'available':manifest['available_sources'][source],'authorized':True,'cost':COSTS[source]} for source in COSTS}
 with connect() as c:
  c.execute('DELETE FROM investigation_results WHERE case_id=?',(cid,)); c.execute('DELETE FROM evidence WHERE case_id=?',(cid,)); c.execute('UPDATE cases SET review=NULL,response=NULL,sources=?,case_metadata=? WHERE id=?',(json.dumps(sources),json.dumps({}),cid))
 folder=ROOT/'evidence'/cid
 if folder.exists(): shutil.rmtree(folder)
 demo_release(cid,'network'); return getcase(cid)
@app.post('/api/demo/invalidation-demo')
def disposable_invalidation_demo():
 # This endpoint creates its own new synthetic case; it never accepts an existing evidence ID.
 case=load_demo(DemoIn(scenario_id='account_compromise')); cid=case['id']
 item=next(e for e in list_evidence(cid) if e['source_type']=='network')
 before=assess(cid,check_integrity=True)
 stored=path(getev(item['id']))
 with stored.open('ab') as f: f.write(b'\n# controlled demo modification\n')
 integrity=verify(item['id']); after=assess(cid)
 return {'case_id':cid,'evidence_id':item['id'],'integrity_status':integrity,'before':before,'after':after,'timeline':events(cid,False),'custody':history_custody(item['id']),'message':'A newly created disposable synthetic case was modified; original fixture and other cases were not changed.'}
@app.post('/api/demo/tamper-demo')
def built_in_tamper_demo():
 original=(DATA/'account_compromise'/'network.csv').read_bytes()
 modified=original+b'\n# controlled modification\n'
 original_hash=hashlib.sha256(original).hexdigest(); modified_hash=hashlib.sha256(modified).hexdigest()
 return {'original_sha256':original_hash,'modified_sha256':modified_hash,'match':original_hash==modified_hash,'description':'Synthetic sample compared in memory; source fixture remains unchanged.'}
@app.post('/api/demo/tamper-check')
async def tamper(original:UploadFile=File(...),modified:UploadFile=File(...)):
 a=await original.read(MAX+1); b=await modified.read(MAX+1)
 if not a or not b or max(len(a),len(b))>MAX: fail('Both files must be nonempty and within the size limit')
 h1=hashlib.sha256(a).hexdigest(); h2=hashlib.sha256(b).hexdigest()
 return {'original_sha256':h1,'modified_sha256':h2,'match':h1==h2}

class ResearchConfig(BaseModel):
 scenarios:list[str]|None=None
 dataset:str='expanded'
 support_threshold:float=Field(default=0.8,ge=0.34,le=1)
 contradiction_risk_threshold:float=Field(default=0.2,ge=0,le=1)
 cost_aware:bool=True
 costs:dict[str,float]=Field(default_factory=lambda:dict(COSTS))

@app.post('/api/research/compare')
def research(config:ResearchConfig|None=None):
 config=config or ResearchConfig()
 if config.dataset not in ('expanded','original'): fail('Dataset must be expanded or original')
 if set(config.costs)!=set(COSTS) or any(not math.isfinite(v) or v<0 or v>10000 for v in config.costs.values()): fail('Provide nonnegative modeled costs for all evidence categories')
 root=DATA if config.dataset=='expanded' else DATA.parent/'datasets_original'
 available_manifests=manifests(root); names={m['scenario_id'] for m in available_manifests}
 if config.scenarios is not None and (not config.scenarios or len(set(config.scenarios))!=len(config.scenarios) or not set(config.scenarios)<=names): fail('Select at least one valid scenario, without duplicates')
 selected=[m for m in available_manifests if config.scenarios is None or m['scenario_id'] in config.scenarios]
 truths={'account_compromise':'account_compromise','insider_misuse':'insider_misuse','authorized_backup':'authorized_backup','incomplete_evidence':None,'contradictory_evidence':'authorized_backup'}
 rows=[]
 for manifest in selected:
  scenario=manifest['scenario_id']; available=[s for s in COSTS if manifest['available_sources'][s]]
  for strategy in ('exhaustive','static','adaptive','adaptive_v2'):
   acquired=[]; ev=[]; progression=[]; p=[1/3]*3; stop_reason='all available sources collected'
   while True:
    if not acquired: source='network'
    else:
     obs=observations(ev); p=evaluate_hypotheses(obs); lead_index=p.index(max(p))
     contradiction=any(max(MODEL[s][o])>RULES['contradiction_likelihood_ratio']*MODEL[s][o][lead_index] for s,o in obs.items() if o in MODEL[s])
     remaining=[s for s in available if s not in acquired]
     sufficient=max(p)>=config.support_threshold and sum(x!='unknown' for x in obs.values())>=2 and not contradiction
     candidates={s:{'available':s in remaining,'authorized':True,'cost':config.costs[s]} for s in COSTS}
     ranked=rank_sources(p,candidates,config.cost_aware,config.support_threshold)
     v2_pending=any((r['potential_contradiction_risk'] or 0)>=config.contradiction_risk_threshold for r in ranked) or (obs.get('network')=='unexpected_network_transfer' and 'file_activity' in remaining)
     if not remaining: break
     if strategy!='exhaustive' and sufficient and not (strategy=='adaptive_v2' and v2_pending): stop_reason='automatic sufficiency'; break
     if strategy in ('adaptive','adaptive_v2'): source=ranked[0]['source_type']
     else: source=next(s for s in ('file_activity','authentication','network') if s in remaining)
    f=fixture(scenario,source,root); parsed=parse(f.read_bytes(),source,f.name)
    ev += [{'source_type':source,'details':e['details']} for e in parsed]; acquired.append(source)
    progression.append({'step':len(acquired),'source_type':source,'entropy_bits':entropy(evaluate_hypotheses(observations(ev)))})
   obs=observations(ev); p=evaluate_hypotheses(obs); leaders=[HYPOTHESES[i] for i,v in enumerate(p) if math.isclose(v,max(p),abs_tol=1e-9)]; lead=leaders[0] if len(leaders)==1 else None
   contradiction=any(max(MODEL[s][o])>RULES['contradiction_likelihood_ratio']*MODEL[s][o][p.index(max(p))] for s,o in obs.items() if o in MODEL[s])
   sufficient=max(p)>=config.support_threshold and sum(x!='unknown' for x in obs.values())>=2 and not contradiction
   outcome='inconclusive' if not sufficient or not lead else 'correct' if lead==truths[scenario] else 'incorrect'
   initial_entropy=entropy(evaluate_hypotheses(observations([e for e in ev if e['source_type']=='network'])))
   # Evaluation-only audit of withheld sources, after the acquisition policy has stopped.
   full_events=[]
   for available_source in available:
    f=fixture(scenario,available_source,root)
    full_events.extend({'source_type':available_source,'details':row['details']} for row in parse(f.read_bytes(),available_source,f.name))
   full_observations=observations(full_events); full_p=evaluate_hypotheses(full_observations)
   withheld=bool(lead and any(source not in acquired and outcome in MODEL[source] and max(MODEL[source][outcome])>RULES['contradiction_likelihood_ratio']*MODEL[source][outcome][HYPOTHESES.index(lead)] for source,outcome in full_observations.items()))
   changed=bool(lead and (full_p[HYPOTHESES.index(lead)]<config.support_threshold or full_p.index(max(full_p))!=HYPOTHESES.index(lead)))
   premature=stop_reason=='automatic sufficiency' and bool(set(available)-set(acquired)) and (withheld or changed)
   rows.append({'entropy_progression':progression,'entropy_reduction':initial_entropy-entropy(p),'scenario':scenario,'strategy':strategy,'collection_order':acquired,'sources_examined':len(acquired),'estimated_cost':sum(config.costs[s] for s in acquired),'final_hypothesis':lead,'leading_hypotheses':leaders,'posterior':dict(zip(HYPOTHESES,p)),'final_support':max(p),'final_entropy':entropy(p),'outcome':outcome,'stop_reason':stop_reason,'premature_stop':premature,'contradictory_evidence_uncollected':withheld,'expected_abstention':truths[scenario] is None})
 metrics={}
 for strategy in ('exhaustive','static','adaptive','adaptive_v2'):
  group=[x for x in rows if x['strategy']==strategy]; total=len(group); abstentions=[x for x in group if x['expected_abstention']]
  metrics[strategy]={'correct_rate':sum(x['outcome']=='correct' for x in group)/total,'incorrect_rate':sum(x['outcome']=='incorrect' for x in group)/total,'inconclusive_rate':sum(x['outcome']=='inconclusive' for x in group)/total,'sources_examined':sum(x['sources_examined'] for x in group),'average_sources':sum(x['sources_examined'] for x in group)/total,'estimated_cost':sum(x['estimated_cost'] for x in group),'average_cost':sum(x['estimated_cost'] for x in group)/total,'premature_stops':sum(x['premature_stop'] for x in group),'expected_abstention_accuracy':sum(x['outcome']=='inconclusive' for x in abstentions)/len(abstentions) if abstentions else None}
 baseline=metrics['exhaustive']
 for metric in metrics.values():
  metric['acquisition_reduction_percent']=100*(baseline['sources_examined']-metric['sources_examined'])/baseline['sources_examined'] if baseline['sources_examined'] else 0
  metric['cost_reduction_percent']=100*(baseline['estimated_cost']-metric['estimated_cost'])/baseline['estimated_cost'] if baseline['estimated_cost'] else None
 samples=[]
 for manifest in selected:
  original=fixture(manifest['scenario_id'],'network',root).read_bytes()
  modified=original+b'\n# controlled research modification\n'
  original_hash=hashlib.sha256(original).hexdigest(); modified_hash=hashlib.sha256(modified).hexdigest()
  samples.append({'scenario':manifest['scenario_id'],'original_sha256':original_hash,'modified_sha256':modified_hash,'detected':original_hash!=modified_hash,'unchanged_control_matches':original_hash==hashlib.sha256(original).hexdigest()})
 tampering={'samples':len(samples),'detected':sum(x['detected'] for x in samples),'unchanged_controls_matched':sum(x['unchanged_control_matches'] for x in samples),'results':samples,'method':'SHA-256 of original fixture bytes compared with an in-memory copy containing an appended modification.','limitation':'Synthetic sample only; this does not establish universal detection or source authenticity.'}
 return {'configuration':config.model_dump(),'results':rows,'metrics':metrics,'tampering_detection':tampering,'limitations':['Synthetic scenarios and modeled collection costs are not generalizable.','Automatic sufficiency is not investigator review.']}
