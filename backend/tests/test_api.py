import io, os, tempfile
os.environ["AXIOM_STORAGE"]=tempfile.mkdtemp(prefix="axiom-tests-")
from fastapi.testclient import TestClient
from main import app
client=TestClient(app)
def test_demo_and_report():
 r=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}); assert r.status_code==200
 cid=r.json()['id']
 assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'}).status_code==200
 assert client.get(f'/api/cases/{cid}/investigation').json()['posterior']['account_compromise']>.87
 assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'file_activity'}).status_code==200
 result=client.get(f'/api/cases/{cid}/investigation').json()
 assert abs(result['posterior']['authorized_backup']-5/7)<1e-9
 assert result['status']=='INCONCLUSIVE'
 assert client.get(f'/api/cases/{cid}/report').content.startswith(b'%PDF')
 assert client.post(f'/api/demo/{cid}/reset').status_code==200
 assert len(client.get(f'/api/cases/{cid}/evidence').json())==1

def test_tamper():
 response=client.post('/api/demo/tamper-check',files={'original':('a.csv',b'abc'),'modified':('b.csv',b'abd')})
 assert response.status_code==200 and not response.json()['match']

def test_research():
 r=client.post('/api/research/compare'); assert r.status_code==200 and len(r.json()['results'])==20


def test_integrity_failure_invalidates_reasoning_and_review():
 from main import getev, path
 case=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json(); cid=case['id']
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'})
 client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Needs more evidence'})
 evidence=client.get(f'/api/cases/{cid}/evidence').json()
 auth=next(e for e in evidence if e['source_type']=='authentication')
 target=path(getev(auth['id'])); target.write_bytes(target.read_bytes()+b'changed')
 result=client.post(f'/api/evidence/{auth["id"]}/verify').json()
 assert result['integrity_status']=='HASH_MISMATCH'
 assert 'authentication' not in result['investigation']['observations']
 assert client.get(f'/api/cases/{cid}').json()['review']['fresh'] is False
 assert any(x['action']=='INTEGRITY_FAILED' for x in client.get(f'/api/evidence/{auth["id"]}/custody').json())

def test_duplicate_evidence_does_not_add_events():
 case=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json(); cid=case['id']
 before=client.get(f'/api/cases/{cid}/timeline').json()
 result=client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'network'}).json()
 assert result['duplicate'] is True
 assert len(client.get(f'/api/cases/{cid}/timeline').json())==len(before)


def test_empty_and_tied_models_do_not_name_a_leader():
 case=client.post('/api/cases',json={'name':'Empty'}).json(); cid=case['id']
 result=client.get(f'/api/cases/{cid}/investigation').json()
 assert result['leading_hypothesis'] is None and result['leading_hypotheses']==[]
 plan=client.post(f'/api/cases/{cid}/response',json={}).json()
 assert not any('account protection' in action for action in plan['actions'])
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'account_compromise','notes':'unsupported'}).status_code==400
 demo=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json()
 result=client.get(f'/api/cases/{demo["id"]}/investigation').json()
 assert result['leading_hypothesis'] is None
 assert set(result['leading_hypotheses'])=={'account_compromise','insider_misuse'}

def test_page_reads_do_not_add_custody():
 demo=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json(); cid=demo['id']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 before=len(client.get(f'/api/evidence/{eid}/custody').json())
 for suffix in ('summary','timeline','graph','investigation'):
  assert client.get(f'/api/cases/{cid}/{suffix}').status_code==200
 assert len(client.get(f'/api/evidence/{eid}/custody').json())==before

def test_adaptive_v2_preserves_v1_and_checks_corroboration():
 results=client.post('/api/research/compare').json()['results']
 rows={r['strategy']:r for r in results if r['scenario']=='contradictory_evidence'}
 assert rows['adaptive']['contradictory_evidence_uncollected']
 assert 'file_activity' in rows['adaptive_v2']['collection_order']

def test_scope_changes_assessment_and_preserves_evidence():
 demo=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json(); cid=demo['id']
 assert client.patch(f'/api/cases/{cid}',json={'scope':{'target_hostname':'OTHER-HOST'}}).status_code==200
 result=client.get(f'/api/cases/{cid}/investigation').json()
 assert result['leading_hypothesis'] is None and result['out_of_scope_count']==len(client.get(f'/api/cases/{cid}/timeline').json())
 assert len(client.get(f'/api/cases/{cid}/evidence').json())==1
 assert client.patch(f'/api/cases/{cid}',json={'scope':{'destination_ip':'invalid'}}).status_code==400

def test_ranking_mode_and_model_based_risk():
 demo=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json(); cid=demo['id']
 before=client.get(f'/api/cases/{cid}/investigation').json()
 assert before['recommendations'][0]['source_type']=='authentication'
 assert client.patch(f'/api/cases/{cid}',json={'cost_aware':False}).status_code==200
 after=client.get(f'/api/cases/{cid}/investigation').json()
 assert after['recommendations'][0]['source_type']=='file_activity'
 assert after['recommendations'][0]['ranking_mode']=='information_gain'
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'})
 after=client.get(f'/api/cases/{cid}/investigation').json()
 assert after['status']=='PENDING_CORROBORATION'
 assert 0<=after['recommendations'][0]['potential_contradiction_risk']<=1

def test_builtin_tampering_and_report_formats():
 result=client.post('/api/demo/tamper-demo').json()
 assert result['match'] is False and len(result['original_sha256'])==64
 demo=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json(); cid=demo['id']
 for report_type in ('summary','detailed'):
  response=client.get(f'/api/cases/{cid}/report',params={'report_type':report_type})
  assert response.status_code==200 and response.content.startswith(b'%PDF')
 assert client.get(f'/api/cases/{cid}/report',params={'report_type':'invalid'}).status_code==400

def test_disposable_invalidation_demo_does_not_modify_fixture():
 from main import DATA
 fixture=DATA/'account_compromise'/'network.csv'; original=fixture.read_bytes()
 result=client.post('/api/demo/invalidation-demo').json()
 assert result['integrity_status']=='HASH_MISMATCH'
 assert result['after']['observations']=={}
 assert any(not e['valid'] for e in result['timeline'])
 assert any(c['action']=='INTEGRITY_FAILED' for c in result['custody'])
 assert fixture.read_bytes()==original
 assert client.post(f'/api/demo/{result["case_id"]}/reset').status_code==200

def test_reset_restores_demo_source_settings():
 demo=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json(); cid=demo['id']
 assert client.patch(f'/api/cases/{cid}/sources',json={'authentication':{'available':False,'cost':88}}).status_code==200
 assert client.patch(f'/api/cases/{cid}',json={'scope':{'target_hostname':'other'}}).status_code==200
 assert client.post(f'/api/demo/{cid}/reset').status_code==200
 restored=client.get(f'/api/cases/{cid}').json()
 assert restored['sources']['authentication']['available'] is True
 assert restored['sources']['authentication']['cost']==3
 assert restored['case_metadata'].get('scope',{})=={}

def test_semantic_duplicate_preserves_both_source_references():
 cid=client.post('/api/cases',json={'name':'Duplicate test'}).json()['id']
 base={'source_type':'network','source_description':'lab','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T09:00:00Z','authorized':'true','synthetic':'true'}
 first=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction\nN1,2026-11-29T09:00:00Z,PC1,192.0.2.1,198.51.100.1,100,outbound\n'
 second=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,protocol\nN1,2026-11-29T09:00:00+00:00,PC1,192.0.2.1,198.51.100.1,100,outbound,tcp\n'
 for raw in (first,second):
  response=client.post(f'/api/cases/{cid}/evidence',data=base,files={'file':('network.csv',raw,'text/csv')})
  assert response.status_code==200
 timeline=client.get(f'/api/cases/{cid}/timeline').json()
 assert len(timeline)==1 and len(timeline[0]['source_references'])==2


def test_research_incomplete_scenario_reports_tie():
 rows=client.post('/api/research/compare').json()['results']
 for row in rows:
  if row['scenario']=='incomplete_evidence':
   assert row['final_hypothesis'] is None
   assert set(row['leading_hypotheses'])=={'account_compromise','insider_misuse'}

def test_conflicting_duplicate_context_is_not_used_as_certain():
 cid=client.post('/api/cases',json={'name':'Conflicting exports'}).json()['id']
 meta={'source_type':'network','source_description':'lab','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T09:00:00Z','authorized':'true','synthetic':'true'}
 header='event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\n'
 for flag in ('true','false'):
  row=f'N1,2026-11-29T09:00:00Z,PC1,192.0.2.1,198.51.100.1,120000000,outbound,{flag}\n'
  response=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('network.csv',(header+row).encode(),'text/csv')})
  assert response.status_code==200
 timeline=client.get(f'/api/cases/{cid}/timeline').json()
 assert len(timeline)==1 and 'expected_transfer' in timeline[0]['conflicting_fields']
 assert client.get(f'/api/cases/{cid}/investigation').json()['observations']['network']=='unknown'


def test_research_configuration_and_original_dataset():
 response=client.post('/api/research/compare',json={'scenarios':['contradictory_evidence'],'dataset':'original','support_threshold':0.8,'contradiction_risk_threshold':0.2,'cost_aware':False,'costs':{'authentication':3,'file_activity':5,'network':4}})
 assert response.status_code==200
 data=response.json(); assert len(data['results'])==4 and data['configuration']['dataset']=='original'
 assert all('stop_reason' in item for item in data['results'])
 assert client.post('/api/research/compare',json={'scenarios':[]}).status_code==400

def test_review_history_acknowledgment_and_checklist():
 case=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json(); cid=case['id']
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'})
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'file_activity'})
 first=client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'More evidence required','contradiction_acknowledgment':'Backup and authentication disagree.'})
 assert first.status_code==200
 second=client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Reviewed again'})
 assert second.status_code==200 and len(client.get(f'/api/cases/{cid}').json()['case_metadata']['review_history'])==1
 plan=client.post(f'/api/cases/{cid}/response',json={'ongoing_harm':True}).json()
 assert plan['priority']=='Urgent containment'
 update=client.patch(f'/api/cases/{cid}/response',json={'index':0,'status':'reviewed','notes':'Human review only'})
 assert update.status_code==200 and update.json()['checklist']['0']['status']=='reviewed'

def test_findings_reference_triggering_records():
 case=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json(); cid=case['id']
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'})
 result=client.get(f'/api/cases/{cid}/investigation').json()
 finding=next(f for f in result['findings'] if f['source_type']=='authentication')
 assert finding['rule_id']=='AUTH-002' and len(finding['event_ids'])==1 and finding['source_references']

def test_equivalent_record_is_visible_from_each_evidence_item():
 cid=client.post('/api/cases',json={'name':'Duplicate links'}).json()['id']
 meta={'source_type':'network','source_description':'lab','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T09:00:00Z','authorized':'true','synthetic':'true'}
 header='event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction'
 for raw in ((header+'\nN1,2026-11-29T09:00:00Z,PC1,192.0.2.1,198.51.100.1,100,outbound\n'),(header+',protocol\nN1,2026-11-29T09:00:00+00:00,PC1,192.0.2.1,198.51.100.1,100,outbound,tcp\n')):
  assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('network.csv',raw.encode(),'text/csv')}).status_code==200
 for item in client.get(f'/api/cases/{cid}/evidence').json():
  assert len(client.get(f'/api/evidence/{item["id"]}/events').json())==1

def test_supported_review_records_justified_model_disagreement():
 demo=client.post('/api/demo/load',json={'scenario_id':'insider_misuse'}).json(); cid=demo['id']
 for source in ('authentication','file_activity'): assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':source}).status_code==200
 before=client.get(f'/api/cases/{cid}/investigation').json(); assert before['status']=='READY_FOR_REVIEW'
 evidence=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 body={'conclusion':'account_compromise','notes':'Alternative hypothesis merits review','supporting_evidence_ids':[evidence]}
 assert client.post(f'/api/cases/{cid}/review',json=body).status_code==400
 body['disagreement_justification']='The analyst considers a separate account misuse pathway.'
 response=client.post(f'/api/cases/{cid}/review',json=body); assert response.status_code==200
 assert client.get(f'/api/cases/{cid}/investigation').json()['posterior']==before['posterior']

def test_research_zero_cost_and_explicit_fixture_sets():
 config={'scenarios':['incomplete_evidence'],'dataset':'original','costs':{'authentication':0,'file_activity':0,'network':0}}
 result=client.post('/api/research/compare',json=config)
 assert result.status_code==200
 assert result.json()['metrics']['adaptive']['cost_reduction_percent'] is None
 assert result.json()['metrics']['adaptive']['expected_abstention_accuracy']==1

def test_network_finding_contains_actual_evidence_references():
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 assessment=client.get(f'/api/cases/{cid}/investigation').json()
 finding=next(f for f in assessment['findings'] if f['source_type']=='network')
 assert finding['rule_id']=='NET-001' and finding['event_ids'] and finding['source_references']
 assert all(r['evidence_id'] in finding['evidence_ids'] for r in finding['source_references'])

def test_graph_exposes_documented_entities_and_evidence():
 cid=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json()['id']
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'file_activity'})
 result=client.get(f'/api/cases/{cid}/graph').json()
 kinds={node['kind'] for node in result['nodes']}
 assert {'event','evidence','hostname','username','source_ip','destination_ip','file_name','job_id'}<=kinds
 assert any(edge['label']=='source evidence' for edge in result['edges'])

def test_report_preview_is_inline_and_does_not_record_export():
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 before=len(client.get(f'/api/evidence/{eid}/custody').json())
 result=client.get(f'/api/cases/{cid}/report?preview=true')
 assert result.status_code==200 and result.headers['content-disposition'].startswith('inline') and result.content.startswith(b'%PDF')
 assert len(client.get(f'/api/evidence/{eid}/custody').json())==before

def test_possible_duplicate_ids_do_not_increase_model_certainty():
 cid=client.post('/api/cases',json={'name':'Ambiguous duplicates'}).json()['id']
 meta={'source_type':'network','source_description':'lab','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T09:00:00Z','authorized':'true','synthetic':'true'}
 raw=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\nN1,2026-11-29T09:00:00Z,PC1,192.0.2.1,198.51.100.1,60000000,outbound,false\nN2,2026-11-29T09:00:00Z,PC1,192.0.2.1,198.51.100.1,60000000,outbound,false\n'
 assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('network.csv',raw,'text/csv')}).status_code==200
 result=client.get(f'/api/cases/{cid}/investigation').json()
 assert result['observations']['network']=='unknown'
 assert any(e.get('possible_duplicate_event_ids') for e in client.get(f'/api/cases/{cid}/timeline').json())

def test_research_progression_and_graph_relationship_provenance():
 result=client.post('/api/research/compare',json={'scenarios':['contradictory_evidence']}).json()
 for row in result['results']:
  assert len(row['entropy_progression'])==row['sources_examined']
  assert abs(row['entropy_progression'][-1]['entropy_bits']-row['final_entropy'])<1e-9
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 edges=client.get(f'/api/cases/{cid}/graph').json()['edges']
 assert edges and all(edge['relationship_type'] in ('observed','inferred_association') and edge['evidence_ids'] for edge in edges)

def test_inferred_account_host_has_valid_source_and_response_activity():
 cid=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json()['id']
 client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':'authentication'})
 graph=client.get(f'/api/cases/{cid}/graph').json()
 inferred=[e for e in graph['edges'] if e['relationship_type']=='inferred_association']
 assert inferred and all(e['event_ids'] and e['evidence_ids'] for e in inferred)
 plan=client.post(f'/api/cases/{cid}/response',json={'notes':'Record investigator context'}).json()
 assert plan['generated_at'] and plan['inputs']['notes']=='Record investigator context'
 client.patch(f'/api/cases/{cid}/response',json={'index':0,'status':'reviewed','notes':'Checked'})
 activity=client.get(f'/api/cases/{cid}').json()['case_metadata']['response_activity']
 assert len(activity)==2 and all(a['timestamp'] for a in activity)
 auth=next(e for e in client.get(f'/api/cases/{cid}/evidence').json() if e['source_type']=='authentication')
 from main import getev,path
 target=path(getev(auth['id'])); target.write_bytes(target.read_bytes()+b'changed')
 client.post(f'/api/evidence/{auth["id"]}/verify')
 assert not any(e['relationship_type']=='inferred_association' for e in client.get(f'/api/cases/{cid}/graph').json()['edges'])

def test_research_tampering_metric_uses_selected_fixtures_without_modification():
 from main import DATA
 fixture=DATA/'contradictory_evidence'/'network.csv'; before=fixture.read_bytes()
 result=client.post('/api/research/compare',json={'scenarios':['contradictory_evidence']}).json()['tampering_detection']
 assert result['samples']==result['detected']==result['unchanged_controls_matched']==1
 assert result['results'][0]['original_sha256']!=result['results'][0]['modified_sha256']
 assert fixture.read_bytes()==before

def test_request_validation_has_consistent_safe_envelope():
 response=client.post('/api/cases',json={})
 assert response.status_code==422
 detail=response.json()['detail']
 assert detail['code']=='VALIDATION_ERROR' and detail['message'] and detail['fields']
 assert any('name' in field['location'] for field in detail['fields'])

def test_normalized_event_fields_preserve_original_details():
 cid=client.post('/api/demo/load',json={'scenario_id':'contradictory_evidence'}).json()['id']
 rows=client.get(f'/api/cases/{cid}/timeline').json()
 assert rows
 for e in rows:
  assert e['event_id']==e['id'] and e['original_timestamp']==e['details']['timestamp']
  assert e['hostname']==e['details']['hostname'] and e['event_type'].startswith(e['source_type']+'_')
  assert e['description'] and e['source_references']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 assert all(e['event_type'] for e in client.get(f'/api/evidence/{eid}/events').json())

def test_read_rechecks_modified_evidence_and_invalidates_state():
 from main import getev,path
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Initial review'})
 client.post(f'/api/cases/{cid}/response',json={})
 file=path(getev(eid)); file.write_bytes(file.read_bytes()+b'changed')
 result=client.get(f'/api/cases/{cid}/summary').json()
 assert result['investigation']['integrity_warning'] and not result['investigation']['observations']
 assert result['case']['review']['fresh'] is False and result['case']['response']['fresh'] is False
 assert all(not e['valid'] for e in client.get(f'/api/cases/{cid}/timeline').json())
 assert not client.get(f'/api/cases/{cid}/graph').json()['nodes']
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='HASH_MISMATCH'
 failures=[x for x in client.get(f'/api/evidence/{eid}/custody').json() if x['action']=='INTEGRITY_FAILED']
 assert len(failures)==1

def test_read_detects_missing_then_restored_evidence():
 from main import getev,path
 cid=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json()['id']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']; file=path(getev(eid)); original=file.read_bytes()
 file.unlink()
 assert client.get(f'/api/cases/{cid}/investigation').json()['integrity_warning']
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='MISSING'
 file.write_bytes(original)
 result=client.get(f'/api/cases/{cid}/summary').json()
 assert not result['investigation']['integrity_warning']
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='VERIFIED'
 history=client.get(f'/api/evidence/{eid}/custody').json()
 assert len([r for r in history if r['action']=='INTEGRITY_FAILED'])==1
