import hashlib, io, json, os, shutil, uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from database import ROOT,connect,init
from parsing import parse,observations
from model import HYPOTHESES,MODEL,COSTS,RULES,evaluate_hypotheses,entropy,rank_sources

init(); app=FastAPI(title='AxiomDFIR',version='1.0')
app.add_middleware(CORSMiddleware,allow_origins=os.environ.get('AXIOM_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),allow_methods=['*'],allow_headers=['*'])
DATA=Path(__file__).resolve().parents[1]/'datasets'
MAX=int(os.environ.get('AXIOM_MAX_UPLOAD_BYTES','5242880'))
def uid(): return str(uuid.uuid4())
def now(): return datetime.now(timezone.utc).isoformat()
def fail(message,status=400): raise HTTPException(status_code=status,detail={'code':'INVALID_REQUEST','message':message,'fields':[]})
def getcase(case_id):
 with connect() as c: row=c.execute('SELECT * FROM cases WHERE id=?',(case_id,)).fetchone()
 if not row: fail('Case not found',404)
 d=dict(row); d['sources']=json.loads(d['sources']); d['review']=json.loads(d['review']) if d['review'] else None; d['response']=json.loads(d['response']) if d['response'] else None; return d
def getev(eid):
 with connect() as c: row=c.execute('SELECT * FROM evidence WHERE id=?',(eid,)).fetchone()
 if not row: fail('Evidence not found',404)
 d=dict(row); d['metadata']=json.loads(d['metadata']); return d
def public(e):
 e=dict(e); e.pop('stored_filename',None); return e
def path(e): return ROOT/'evidence'/e['case_id']/e['id']/e['stored_filename']
def custody(c,eid,action,details='',actor='system'):
 c.execute('INSERT INTO custody_history VALUES(?,?,?,?,?,?)',(uid(),eid,action,actor,now(),details))
def verify(eid):
 e=getev(eid); p=path(e); h=hashlib.sha256()
 try:
  with p.open('rb') as f:
   for chunk in iter(lambda:f.read(65536),b''): h.update(chunk)
  status='VERIFIED' if h.hexdigest()==e['sha256'] else 'HASH_MISMATCH'
 except FileNotFoundError: status='MISSING'
 with connect() as c:
  c.execute('UPDATE evidence SET integrity_status=? WHERE id=?',(status,eid))
  custody(c,eid,'INTEGRITY_VERIFIED' if status=='VERIFIED' else 'INTEGRITY_FAILED',status)
  if status!=e['integrity_status']: c.execute('UPDATE cases SET review=NULL,response=NULL WHERE id=?',(e['case_id'],))
 return status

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
   c.execute('INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?)',(eid,case_id,Path(filename).name,stored,source,json.dumps(meta),digest,'VERIFIED',now(),len(data)))
   custody(c,eid,'EVIDENCE_REGISTERED',actor=meta.get('collector','unknown')); custody(c,eid,'HASH_CALCULATED',digest); custody(c,eid,'ANALYSIS_STARTED')
   for row in rows: c.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',(uid(),case_id,eid,source,row['timestamp_utc'],row['raw_reference'],json.dumps(row['details'])))
   custody(c,eid,'ANALYSIS_COMPLETED',f'{len(rows)} records'); c.execute('UPDATE cases SET review=NULL,response=NULL WHERE id=?',(case_id,))
 except Exception:
  shutil.rmtree(folder,ignore_errors=True); raise
 return public(getev(eid))
def events(case_id,valid_only=True):
 getcase(case_id)
 with connect() as c:
  rows=c.execute('SELECT events.*, evidence.integrity_status FROM events JOIN evidence ON evidence.id=events.evidence_id WHERE events.case_id=? ORDER BY timestamp_utc,id',(case_id,)).fetchall()
 result=[]; seen=set()
 for r in rows:
  e=dict(r); e['details']=json.loads(e['details']); e['valid']=e['integrity_status']=='VERIFIED'
  if valid_only and not e['valid']: continue
  key=(e['source_type'],json.dumps(e['details'],sort_keys=True))
  if key in seen: continue
  seen.add(key); result.append(e)
 return result
def assess(case_id,save=True):
 case=getcase(case_id)
 with connect() as c: ev=[dict(x) for x in c.execute('SELECT * FROM evidence WHERE case_id=?',(case_id,)).fetchall()]
 for e in ev: verify(e['id'])
 case=getcase(case_id); es=events(case_id); obs=observations(es); p=evaluate_hypotheses(obs)
 sources=case['sources']
 for source in sources: sources[source]['examined']=any(e['source_type']==source and e['integrity_status']=='VERIFIED' for e in [getev(x['id']) for x in ev])
 ranks=rank_sources(p,sources,case.get('cost_aware',True)); lead=HYPOTHESES[p.index(max(p))]
 invalid=any(getev(e['id'])['integrity_status']!='VERIFIED' for e in ev)
 matrix=[]
 for source,outcome in obs.items():
  if outcome not in MODEL[source]: continue
  likelihood=MODEL[source][outcome]; favored=HYPOTHESES[likelihood.index(max(likelihood))]
  matrix.append({'source':source,'outcome':outcome,'likelihoods':dict(zip(HYPOTHESES,likelihood)),'favored_hypothesis':favored,'contradiction':max(likelihood)>RULES['contradiction_likelihood_ratio']*likelihood[HYPOTHESES.index(lead)]})
 informative=sum(x!='unknown' for x in obs.values()); contradiction=any(m['contradiction'] for m in matrix)
 status='READY_FOR_REVIEW' if max(p)>=RULES['support_threshold'] and informative>=2 and not invalid and not contradiction else ('ADDITIONAL_EVIDENCE_REQUIRED' if ranks else 'INCONCLUSIVE') if ev else 'NOT_STARTED'
 result={'observations':obs,'posterior':dict(zip(HYPOTHESES,p)),'entropy_bits':entropy(p),'leading_hypothesis':lead,'status':status,'recommendations':ranks,'matrix':matrix,'integrity_warning':invalid,'limitations':['Illustrative, uncalibrated likelihoods; support is not a probability of guilt.','Conditional independence is assumed; backup corroboration can reuse network evidence.','A matching hash does not establish truth or lawful acquisition.']}
 sig=hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()
 if save:
  with connect() as c:
   last=c.execute('SELECT signature FROM investigation_results WHERE case_id=? ORDER BY rowid DESC LIMIT 1',(case_id,)).fetchone()
   if not last or last['signature']!=sig: c.execute('INSERT INTO investigation_results VALUES(?,?,?,?,?)',(uid(),case_id,sig,now(),json.dumps(result)))
 return result
class CaseIn(BaseModel):
 name:str=Field(min_length=1,max_length=200); description:str=''
class DemoIn(BaseModel): scenario_id:str
class ReleaseIn(BaseModel): source_type:str
class ReviewIn(BaseModel): conclusion:str; notes:str=''
class ResponseIn(BaseModel): severity:str='medium'; ongoing_harm:bool=False; volatile_evidence_available:bool=False

def newcase(name,description='',scenario=None,sources=None):
 cid=uid(); sources=sources or {s:{'available':True,'authorized':True,'cost':cost} for s,cost in COSTS.items()}
 with connect() as c: c.execute('INSERT INTO cases VALUES(?,?,?,?,?,?,NULL,NULL)',(cid,name,description,now(),scenario,json.dumps(sources)))
 return getcase(cid)
@app.get('/api/health')
def health(): return {'status':'ok','database':'available','model_version':'1.0.0'}
@app.post('/api/cases',status_code=201)
def create_case(body:CaseIn): return newcase(body.name,body.description)
@app.get('/api/cases')
def list_cases():
 with connect() as c: ids=[x['id'] for x in c.execute('SELECT id FROM cases ORDER BY created_at DESC')]
 return [getcase(i) for i in ids]
@app.get('/api/cases/{cid}')
def case(cid:str): return getcase(cid)
@app.patch('/api/cases/{cid}')
def update_case(cid:str,body:CaseIn):
 getcase(cid)
 with connect() as c: c.execute('UPDATE cases SET name=?,description=? WHERE id=?',(body.name,body.description,cid))
 return getcase(cid)
@app.get('/api/cases/{cid}/summary')
def summary(cid:str):
 result=assess(cid)
 return {'case':getcase(cid),'evidence_count':len(list_evidence(cid)),'event_count':len(events(cid)),'investigation':result}
@app.get('/api/cases/{cid}/evidence')
def list_evidence(cid:str):
 getcase(cid)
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
 return upload(cid,source_type,file.filename or '',data,{'source_description':source_description,'collector':collector,'acquisition_method':acquisition_method,'acquired_at':acquired_at,'authorized':authorized,'synthetic':synthetic,'provenance_notes':provenance_notes})
@app.get('/api/evidence/{eid}')
def evidence(eid:str): return public(getev(eid))
@app.post('/api/evidence/{eid}/verify')
def verify_endpoint(eid:str):
 status=verify(eid); result=assess(getev(eid)['case_id']); return {'integrity_status':status,'investigation':result}
@app.get('/api/evidence/{eid}/custody')
def history_custody(eid:str):
 getev(eid)
 with connect() as c: return [dict(r) for r in c.execute('SELECT * FROM custody_history WHERE evidence_id=? ORDER BY rowid',(eid,))]
@app.get('/api/evidence/{eid}/events')
def evidence_events(eid:str):
 e=getev(eid); verify(eid); return [x for x in events(e['case_id'],False) if x['evidence_id']==eid]
@app.get('/api/cases/{cid}/timeline')
def timeline(cid:str):
 assess(cid); return events(cid,False)
@app.get('/api/cases/{cid}/graph')
def graph(cid:str):
 assess(cid); es=events(cid); nodes={}; edges=[]
 for e in es:
  eid=e['id']; nodes[eid]={'id':eid,'label':e['details'].get('event_id',eid),'kind':'event'}
  for key in ('hostname','username','source_ip','destination_ip'):
   val=e['details'].get(key)
   if val:
    target=f'{key}:{val}'; nodes[target]={'id':target,'label':val,'kind':key}; edges.append({'id':f'{eid}:{target}','source':eid,'target':target,'label':'recorded '+key})
 return {'nodes':list(nodes.values()),'edges':edges,'note':'Shared attributes are associations, not proof of causation.'}
@app.post('/api/cases/{cid}/investigate')
@app.get('/api/cases/{cid}/investigation')
def investigate(cid:str): return assess(cid)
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
 with connect() as c: c.execute('UPDATE cases SET sources=?,review=NULL,response=NULL WHERE id=?',(json.dumps(sources),cid))
 return assess(cid)
@app.post('/api/cases/{cid}/review')
def review(cid:str,body:ReviewIn):
 result=assess(cid)
 with connect() as c: c.execute('UPDATE cases SET review=? WHERE id=?',(json.dumps({'conclusion':body.conclusion,'notes':body.notes,'timestamp':now(),'assessment':result}),cid))
 return getcase(cid)['review']
@app.post('/api/cases/{cid}/response')
def response(cid:str,body:ResponseIn):
 if body.severity not in ('low','medium','high'): fail('Invalid severity')
 result=assess(cid)
 priority='Urgent containment' if body.ongoing_harm else 'Expedited response review' if body.severity=='high' else 'Evidence preservation' if body.volatile_evidence_available else 'Further investigation'
 guidance={'account_compromise':'Preserve authentication and session records; review sessions and consider authorized account protection.', 'insider_misuse':'Preserve file activity; escalate to the authorized team and avoid unsupported accusations.', 'authorized_backup':'Verify the backup authorization, execution records, destination and scope.'}
 plan={'priority':priority,'actions':['Stop ongoing harm through authorized containment; preserve accessible evidence in parallel.' if body.ongoing_harm else 'Preserve available evidence and review authorized response options.', 'Review missing and contradictory evidence; avoid unsupported accusations.',guidance[result['leading_hypothesis']]], 'warnings':['Evidence integrity issue requires review.'] if result['integrity_warning'] else [],'advisory_only':True,'inputs':body.model_dump()}
 with connect() as c: c.execute('UPDATE cases SET response=? WHERE id=?',(json.dumps(plan),cid))
 return plan
@app.get('/api/cases/{cid}/response')
def get_response(cid:str): return getcase(cid)['response']
@app.get('/api/cases/{cid}/report')
def report(cid:str):
 result=assess(cid); case=getcase(cid); evidence=list_evidence(cid); buf=io.BytesIO(); pdf=canvas.Canvas(buf,pagesize=A4); y=800
 def line(s):
  nonlocal y
  for start in range(0,max(1,len(str(s))),105):
   if y<50: pdf.showPage(); y=800
   pdf.drawString(45,y,str(s)[start:start+105]); y-=15
 pdf.setTitle('AxiomDFIR Forensic Investigation Report'); line('AxiomDFIR — Forensic Investigation Report'); line('Case: '+case['name']); line('Generated: '+now()); line('Status: '+('Reviewed' if case['review'] else 'Draft')); line('Investigation: '+result['status']); line('Model support: '+str(result['posterior'])); line('Observations: '+str(result['observations']))
 for e in evidence: line(f"Evidence: {e['original_filename']} | {e['integrity_status']} | SHA-256: {e['sha256']}")
 line('Reasoning matrix: '+str(result['matrix'])); line('Recommendations: '+str(result['recommendations'])); line('Review: '+str(case['review'])); line('Response: '+str(case['response'])); line('Timeline:')
 for event in events(cid,False): line(f"{event['timestamp_utc']} | {event['source_type']} | {event['raw_reference']} | valid={event['valid']} | {event['details']}")
 line('Custody history:')
 with connect() as c:
  for evidence_item in evidence:
   for entry in c.execute('SELECT action,performed_by,timestamp,details FROM custody_history WHERE evidence_id=? ORDER BY rowid',(evidence_item['id'],)):
    line(f"{evidence_item['id']} | {entry['timestamp']} | {entry['action']} | {entry['performed_by']} | {entry['details']}")
 for note in result['limitations']: line('Limitation: '+note)
 pdf.save(); buf.seek(0)
 with connect() as c:
  for e in evidence: custody(c,e['id'],'REPORT_EXPORTED')
 return StreamingResponse(buf,media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="axiomdfir-report.pdf"'})

def manifests():
 return [json.loads(p.read_text()) for p in sorted(DATA.glob('*/manifest.json'))]
def fixture(scenario,source):
 folder=DATA/scenario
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
 with connect() as c:
  c.execute('DELETE FROM investigation_results WHERE case_id=?',(cid,)); c.execute('DELETE FROM evidence WHERE case_id=?',(cid,)); c.execute('UPDATE cases SET review=NULL,response=NULL WHERE id=?',(cid,))
 folder=ROOT/'evidence'/cid
 if folder.exists(): shutil.rmtree(folder)
 demo_release(cid,'network'); return getcase(cid)
@app.post('/api/demo/tamper-check')
async def tamper(original:UploadFile=File(...),modified:UploadFile=File(...)):
 a=await original.read(MAX+1); b=await modified.read(MAX+1)
 if not a or not b or max(len(a),len(b))>MAX: fail('Both files must be nonempty and within the size limit')
 h1=hashlib.sha256(a).hexdigest(); h2=hashlib.sha256(b).hexdigest()
 return {'original_sha256':h1,'modified_sha256':h2,'match':h1==h2}

@app.post('/api/research/compare')
def research():
 truths={'account_compromise':'account_compromise','insider_misuse':'insider_misuse','authorized_backup':'authorized_backup','incomplete_evidence':None,'contradictory_evidence':'authorized_backup'}
 rows=[]
 for manifest in manifests():
  scenario=manifest['scenario_id']; available=[s for s in COSTS if manifest['available_sources'][s]]
  for strategy in ('exhaustive','static','adaptive'):
   acquired=[]; ev=[]; p=[1/3]*3
   while True:
    if not acquired: source='network'
    else:
     obs=observations(ev); p=evaluate_hypotheses(obs)
     lead_index=p.index(max(p))
     contradiction=any(max(MODEL[s][o])>RULES['contradiction_likelihood_ratio']*MODEL[s][o][lead_index] for s,o in obs.items() if o in MODEL[s])
     if strategy!='exhaustive' and max(p)>=RULES['support_threshold'] and sum(x!='unknown' for x in obs.values())>=2 and not contradiction: break
     remaining=[s for s in available if s not in acquired]
     if not remaining: break
     if strategy=='adaptive':
      ranks=rank_sources(p,{s:{'available':s in remaining,'authorized':True,'cost':COSTS[s]} for s in COSTS})
      source=ranks[0]['source_type']
     else: source=next(s for s in ('file_activity','authentication','network') if s in remaining)
    f=fixture(scenario,source); parsed=parse(f.read_bytes(),source,f.name)
    ev += [{'source_type':source,'details':e['details']} for e in parsed]; acquired.append(source)
   obs=observations(ev); p=evaluate_hypotheses(obs); lead=HYPOTHESES[p.index(max(p))]
   contradiction=any(max(MODEL[s][o])>RULES['contradiction_likelihood_ratio']*MODEL[s][o][p.index(max(p))] for s,o in obs.items() if o in MODEL[s])
   sufficient=max(p)>=RULES['support_threshold'] and sum(x!='unknown' for x in obs.values())>=2 and not contradiction
   outcome='inconclusive' if not sufficient else 'correct' if lead==truths[scenario] else 'incorrect'
   initial_net=[e for e in ev if e['source_type']=='network']
   initial_entropy=entropy(evaluate_hypotheses(observations(initial_net)))
   rows.append({'entropy_reduction':initial_entropy-entropy(p),'scenario':scenario,'strategy':strategy,'collection_order':acquired,'sources_examined':len(acquired),'estimated_cost':sum(COSTS[s] for s in acquired),'final_hypothesis':lead,'final_support':max(p),'final_entropy':entropy(p),'outcome':outcome,'contradictory_evidence_uncollected':scenario=='contradictory_evidence' and 'file_activity' not in acquired,'expected_abstention':truths[scenario] is None})
 metrics={}
 for strategy in ('exhaustive','static','adaptive'):
  group=[x for x in rows if x['strategy']==strategy]; total=len(group)
  metrics[strategy]={'correct_rate':sum(x['outcome']=='correct' for x in group)/total,'incorrect_rate':sum(x['outcome']=='incorrect' for x in group)/total,'inconclusive_rate':sum(x['outcome']=='inconclusive' for x in group)/total,'sources_examined':sum(x['sources_examined'] for x in group),'estimated_cost':sum(x['estimated_cost'] for x in group)}
 baseline=metrics['exhaustive']
 for metric in metrics.values():
  metric['acquisition_reduction_percent']=100*(baseline['sources_examined']-metric['sources_examined'])/baseline['sources_examined']
  metric['cost_reduction_percent']=100*(baseline['estimated_cost']-metric['estimated_cost'])/baseline['estimated_cost']
 return {'results':rows,'metrics':metrics,'limitations':['Synthetic scenarios and modeled collection costs are not generalizable.','Automatic sufficiency is not investigator review.']}
