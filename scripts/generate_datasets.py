from pathlib import Path
import csv,json
root=Path(__file__).resolve().parents[1]/'datasets'
scenarios={'account_compromise':('false','interactive'),'insider_misuse':('true','interactive'),'authorized_backup':('true','backup'),'incomplete_evidence':(None,None),'contradictory_evidence':('false','backup')}
for name,(known,kind) in scenarios.items():
 d=root/name; d.mkdir(parents=True,exist_ok=True)
 def write(filename,rows):
  if filename.endswith('.json'): (d/filename).write_text(json.dumps(rows,indent=2))
  else:
   with (d/filename).open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator="\n"); w.writeheader(); w.writerows(rows)
 net=[dict(event_id=f'N{i}',timestamp=f'2026-11-29T09:{12+i:02}:00Z',hostname='PC01',source_ip='192.0.2.10',destination_ip='198.51.100.20',bytes=120000000 if i==0 else 1000,direction='outbound',expected_transfer='false') for i in range(10 if name=='incomplete_evidence' else 4)]
 write('network.csv',net)
 if known:
  auth=[dict(event_id=f'A{i}',timestamp=f'2026-11-29T09:0{i}:00Z',username='employee01',hostname='PC01',source_ip='192.0.2.10',status='success',source_known=known) for i in range(4)]
  write('authentication.csv',auth)
  if kind=='interactive':
   files=[dict(event_id=f'F{i}',timestamp=f'2026-11-29T09:{8+i:02}:00Z',username='employee01',hostname='PC01',file_name='records.csv',operation='read',sensitive='true',access_type='interactive') for i in range(4)]
   write('file_activity.csv',files)
  else:
   files=[dict(event_id=f'F{i}',timestamp=f'2026-11-29T09:{8+i:02}:00Z',username='backup01',hostname='PC01',file_name='records.csv',operation='backup_completed' if i==3 else 'backup_started',access_type='service',job_id='JOB01',authorization_reference='AUTH-123',job_status='success',destination_ip='198.51.100.20') for i in range(4)]
   write('file_activity.json',files)
 manifest={'scenario_id':name,'display_name':name.replace('_',' ').title(),'synthetic':True,'initial_source':'network','available_sources':{'network':True,'authentication':bool(known),'file_activity':bool(known)},'estimated_collection_costs':{'network':4,'authentication':3,'file_activity':5}}
 (d/'manifest.json').write_text(json.dumps(manifest,indent=2))
