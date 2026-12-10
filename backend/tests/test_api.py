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
 rev=client.get(f'/api/cases/{cid}/investigation').json()['assessment_revision']
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Needs more evidence','assessment_revision':rev}).status_code==200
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
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'account_compromise','notes':'missing rev'}).status_code==422
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'account_compromise','notes':'unsupported','assessment_revision':result['assessment_revision']}).status_code==400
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
 assert restored['case_metadata'].get('scope',{})==demo['case_metadata'].get('scope',{})
 assert restored['case_metadata'].get('severity')==demo['case_metadata'].get('severity')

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
 inv_rev=client.get(f'/api/cases/{cid}/investigation').json()['assessment_revision']
 first=client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'More evidence required','contradiction_acknowledgment':'Backup and authentication disagree.','assessment_revision':inv_rev})
 assert first.status_code==200
 second=client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Reviewed again','assessment_revision':inv_rev})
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
 body={'conclusion':'account_compromise','notes':'Alternative hypothesis merits review','supporting_evidence_ids':[evidence],'assessment_revision':before['assessment_revision']}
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

def test_checkpoint_rechecks_modified_evidence_and_invalidates_state():
 from main import getev,path
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 rev=client.get(f'/api/cases/{cid}/investigation').json()['assessment_revision']
 client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Initial review','assessment_revision':rev})
 client.post(f'/api/cases/{cid}/response',json={})
 verified_before=client.get(f'/api/evidence/{eid}').json()['verified_at']
 file=path(getev(eid)); file.write_bytes(file.read_bytes()+b'changed')
 # Routine reads must not rehash or mutate verified_at
 assert client.get(f'/api/evidence/{eid}').json()['verified_at']==verified_before
 assert not client.get(f'/api/cases/{cid}/workspace').json()['investigation']['integrity_warning']
 # Investigation checkpoint detects integrity failure and invalidates state
 result=client.post(f'/api/cases/{cid}/investigate').json()
 assert result['integrity_warning'] and not result['observations']
 cobj=client.get(f'/api/cases/{cid}').json()
 assert cobj['review']['fresh'] is False and cobj['response']['fresh'] is False
 assert all(not e['valid'] for e in client.get(f'/api/cases/{cid}/timeline').json())
 assert not client.get(f'/api/cases/{cid}/graph').json()['nodes']
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='HASH_MISMATCH'
 failures=[x for x in client.get(f'/api/evidence/{eid}/custody').json() if x['action']=='INTEGRITY_FAILED']
 assert len(failures)==1

def test_checkpoint_detects_missing_then_restored_evidence():
 from main import getev,path
 cid=client.post('/api/demo/load',json={'scenario_id':'incomplete_evidence'}).json()['id']
 eid=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']; file=path(getev(eid)); original=file.read_bytes()
 file.unlink()
 assert client.post(f'/api/cases/{cid}/investigate').json()['integrity_warning']
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='MISSING'
 file.write_bytes(original)
 assert client.post(f'/api/cases/{cid}/verify').json()['integrity_changed'] is True
 result=client.get(f'/api/cases/{cid}/summary').json()
 assert not result['investigation']['integrity_warning']
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='VERIFIED'
 history=client.get(f'/api/evidence/{eid}/custody').json()
 assert len([r for r in history if r['action']=='INTEGRITY_FAILED'])==1

def test_authorized_backup_qualified_contradiction_review():
 cid=client.post('/api/demo/load',json={'scenario_id':'authorized_backup'}).json()['id']
 for src in ('authentication','file_activity'):
  assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 assert inv['status']=='QUALIFIED_REVIEW_READY'
 assert inv['contradiction_present'] is True
 assert inv['posterior']['authorized_backup']>0.95
 ev_list=client.get(f'/api/cases/{cid}/evidence').json()
 net_ev=next(e for e in ev_list if e['source_type']=='network')
 file_ev=next(e for e in ev_list if e['source_type']=='file_activity')
 # Simple acknowledgment alone cannot resolve contradiction for supported conclusion
 bad=client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'Looks like backup','contradiction_acknowledgment':'Transfer was backup','supporting_evidence_ids':[file_ev['id']],'assessment_revision':inv['assessment_revision']})
 assert bad.status_code==400
 # Reviewed-unresolved cannot finalize supported conclusion
 bad_unres=client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'Still unresolved','supporting_evidence_ids':[file_ev['id']],'assessment_revision':inv['assessment_revision'],'contradiction_dispositions':[{'observation_id':'network:unexpected_network_transfer','status':'reviewed_unresolved','related_evidence_ids':[file_ev['id']],'explanation':'Checked'}]})
 assert bad_unres.status_code==400
 # Outdated assessment_revision rejected with 409
 stale=client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'Stale','supporting_evidence_ids':[file_ev['id']],'assessment_revision':'deadbeef00000000'})
 assert stale.status_code==409
 # Valid explained_with_supporting_evidence passes and preserves posterior
 ok=client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'Corroborated scheduled backup','supporting_evidence_ids':[file_ev['id'],net_ev['id']],'assessment_revision':inv['assessment_revision'],'contradiction_dispositions':[{'observation_id':'network:unexpected_network_transfer','status':'explained_with_supporting_evidence','related_evidence_ids':[file_ev['id'],net_ev['id']],'explanation':'Outbound flow matches JOB01 backup_completed record and AUTH-123 reference.'}]})
 assert ok.status_code==200
 rev=ok.json()
 assert rev['conclusion']=='authorized_backup' and rev['fresh'] is True
 assert rev['contradiction_dispositions'][0]['status']=='explained_with_supporting_evidence'
 assert client.get(f'/api/cases/{cid}/investigation').json()['posterior']==inv['posterior']

def test_unrelated_evidence_cannot_resolve_contradiction():
 cid=client.post('/api/demo/load',json={'scenario_id':'authorized_backup'}).json()['id']
 for src in ('authentication','file_activity'):
  assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200
 # Scope down to exclude authentication or upload an unrelated background file
 bg_csv=b'event_id,timestamp,username,hostname,file_name,operation\nBG1,2026-11-29T09:05:00Z,intern99,OTHER-PC,notes.txt,read\n'
 meta={'source_type':'file_activity','source_description':'other host','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T10:00:00Z','authorized':'true','synthetic':'true'}
 client.patch(f'/api/cases/{cid}',json={'scope':{'target_hostname':'PC01','account':'employee01'}})
 bg_ev=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('bg.csv',bg_csv,'text/csv')}).json()
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 bad=client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'Trying bg evidence','supporting_evidence_ids':[bg_ev['id']],'assessment_revision':inv['assessment_revision'],'contradiction_dispositions':[{'observation_id':'network:unexpected_network_transfer','status':'explained_with_supporting_evidence','related_evidence_ids':[bg_ev['id']],'explanation':'Unrelated host file'}]})
 assert bad.status_code==400

def test_atomic_evidence_recovery_and_stale_duplicate_check():
 from main import getev,path
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 other_cid=client.post('/api/cases',json={'name':'Other case'}).json()['id']
 ev=client.get(f'/api/cases/{cid}/evidence').json()[0]
 stored=path(getev(ev['id']))
 original_bytes=stored.read_bytes()
 # Delete stored bytes WITHOUT verifying first (DB still has stale VERIFIED)
 stored.unlink()
 meta={'source_type':'network','source_description':'re-export','collector':'analyst','acquisition_method':'backup export','acquired_at':'2026-11-29T10:00:00Z','authorized':'true','synthetic':'true'}
 # Upload original trusted bytes -> must check disk, detect MISSING, offer recovery instead of duplicate
 upload_resp=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('network.csv',original_bytes,'text/csv')}).json()
 assert upload_resp.get('recovery_available') is True and upload_resp['integrity_status']=='MISSING'
 # Cross-case and mismatched hash recovery must fail and preserve original
 bad_hash=client.post(f'/api/evidence/{ev["id"]}/recover',data={'collector':'analyst','recovery_method':'re-acquire','acquired_at':'2026-11-29T10:00:00Z'},files={'file':('network.csv',original_bytes+b'\n','text/csv')})
 assert bad_hash.status_code==400
 assert client.get(f'/api/evidence/{ev["id"]}').json()['is_active'] is True
 # Valid recovery creates new active copy, supersedes failed copy, preserves custody, no double-count
 rec=client.post(f'/api/evidence/{ev["id"]}/recover',data={'collector':'analyst','recovery_method':'trusted backup vault','acquired_at':'2026-11-29T10:05:00Z'},files={'file':('network.csv',original_bytes,'text/csv')})
 assert rec.status_code==200
 new_ev=rec.json()['evidence']
 assert new_ev['replaces_evidence_id']==ev['id'] and new_ev['is_active'] is True and new_ev['integrity_status']=='VERIFIED'
 old_ev=client.get(f'/api/evidence/{ev["id"]}').json()
 assert old_ev['is_active'] is False and old_ev['superseded_by']==new_ev['id']
 assert any(c['action']=='SUPERSEDED_BY_RECOVERY' for c in client.get(f'/api/evidence/{ev["id"]}/custody').json())
 assert any(c['action']=='RECOVERY_REGISTERED' for c in client.get(f'/api/evidence/{new_ev["id"]}/custody').json())
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 assert not inv['integrity_warning'] and inv['historical_integrity_disclosed'] is True
 # Second recovery after tampering the recovered copy also works
 path(getev(new_ev['id'])).write_bytes(b'corrupted')
 rec2=client.post(f'/api/evidence/{new_ev["id"]}/recover',data={'collector':'analyst','recovery_method':'second vault copy','acquired_at':'2026-11-29T10:10:00Z'},files={'file':('network.csv',original_bytes,'text/csv')})
 assert rec2.status_code==200
 active_list=[e for e in client.get(f'/api/cases/{cid}/evidence').json() if e['is_active']]
 assert len(active_list)==1 and active_list[0]['id']==rec2.json()['evidence']['id']
 assert len(client.get(f'/api/cases/{cid}/timeline').json())==len(original_bytes.splitlines())-1

def test_manual_source_authorization_and_availability_consistency():
 cid=client.post('/api/cases',json={'name':'Auth policy test'}).json()['id']
 client.patch(f'/api/cases/{cid}/sources',json={'authentication':{'authorized':False,'available':True}})
 auth_csv=b'event_id,timestamp,username,hostname,source_ip,status,source_known\nA1,2026-11-29T09:00:00Z,employee01,PC01,192.0.2.10,success,false\n'
 meta={'source_type':'authentication','source_description':'auth','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T09:10:00Z','authorized':'true','synthetic':'true'}
 # Frontend authorized=true must not bypass saved unauthorized case setting
 assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('auth.csv',auth_csv,'text/csv')}).status_code==400
 # Authorize and mark unavailable -> requires explicit confirm_source_available
 client.patch(f'/api/cases/{cid}/sources',json={'authentication':{'authorized':True,'available':False}})
 assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('auth.csv',auth_csv,'text/csv')}).status_code==400
 ok=client.post(f'/api/cases/{cid}/evidence',data={**meta,'confirm_source_available':'true'},files={'file':('auth.csv',auth_csv,'text/csv')})
 assert ok.status_code==200
 # Marking source unavailable for future collection must NOT discard already verified evidence
 client.patch(f'/api/cases/{cid}/sources',json={'authentication':{'available':False}})
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 assert inv['observations']['authentication']=='unusual_authentication'

def test_inconclusive_source_not_repeatedly_recommended_and_reads_non_mutating():
 cid=client.post('/api/cases',json={'name':'Inconclusive source test'}).json()['id']
 auth_csv=b'event_id,timestamp,username,hostname,source_ip,status\nA1,2026-11-29T09:00:00Z,employee01,PC01,192.0.2.10,success\n'
 meta={'source_type':'authentication','source_description':'auth','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T09:10:00Z','authorized':'true','synthetic':'true'}
 eid=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('auth.csv',auth_csv,'text/csv')}).json()['id']
 ws1=client.get(f'/api/cases/{cid}/workspace').json()
 assert ws1['source_states']['authentication']['examination_status']=='examined_inconclusive'
 assert not any(r['source_type']=='authentication' for r in ws1['investigation']['recommendations'])
 # Routine reads must not mutate verified_at or add history
 v_time=ws1['evidence'][0]['verified_at']; hist_len=len(ws1['history'])
 client.get(f'/api/cases'); client.get(f'/api/evidence/{eid}'); client.get(f'/api/cases/{cid}/timeline'); client.get(f'/api/cases/{cid}/graph')
 ws2=client.get(f'/api/cases/{cid}/workspace').json()
 assert ws2['evidence'][0]['verified_at']==v_time and len(ws2['history'])==hist_len
 # Marking supplementary_available allows recommending authentication again
 client.patch(f'/api/cases/{cid}/sources',json={'authentication':{'supplementary_available':True}})
 assert any(r['source_type']=='authentication' for r in client.get(f'/api/cases/{cid}/investigation').json()['recommendations'])

def test_severity_invalidates_response_and_report_snapshot_consistency():
 cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 for src in ('authentication','file_activity'): client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src})
 ev_id=client.get(f'/api/cases/{cid}/evidence').json()[0]['id']
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 client.post(f'/api/cases/{cid}/review',json={'conclusion':'account_compromise','notes':'Confirmed compromise indicators','supporting_evidence_ids':[ev_id],'assessment_revision':inv['assessment_revision']})
 client.post(f'/api/cases/{cid}/response',json={'severity':'medium','notes':'Initial'})
 # Report export must keep review fresh
 prev=client.get(f'/api/cases/{cid}/report',params={'report_type':'summary','preview':'true'})
 snap_id=prev.headers['x-axiom-snapshot-id']
 dl=client.get(f'/api/cases/{cid}/report',params={'report_type':'summary','snapshot_id':snap_id})
 assert dl.status_code==200 and dl.content==prev.content
 assert client.get(f'/api/cases/{cid}').json()['review']['fresh'] is True
 # Severity change invalidates response without invalidating review
 client.patch(f'/api/cases/{cid}',json={'severity':'high'})
 cobj=client.get(f'/api/cases/{cid}').json()
 assert cobj['response']['fresh'] is False and cobj['review']['fresh'] is True
 # Scope change makes old report snapshot stale (409)
 client.patch(f'/api/cases/{cid}',json={'scope':{'target_hostname':'OTHER-HOST'}})
 assert client.get(f'/api/cases/{cid}/report',params={'report_type':'summary','snapshot_id':snap_id}).status_code==409

def test_long_content_and_integrity_failure_reports():
 from main import getev,path
 # Empty case report
 empty_cid=client.post('/api/cases',json={'name':'Empty Case Report'}).json()['id']
 for rtype in ('summary','detailed'):
  r=client.get(f'/api/cases/{empty_cid}/report',params={'report_type':rtype})
  assert r.status_code==200 and r.content.startswith(b'%PDF')
 # Long metadata, long filename, long provenance, long investigator notes, XML chars, many events, and integrity failure
 cid=client.post('/api/cases',json={'name':'Long <Content> & Report Case','description':'D'*3500,'investigator':'Analyst <One>'}).json()['id']
 long_desc='Long source description with special <tags> & details. '*120
 long_prov='Extensive provenance documentation block. '*120
 long_fname=('very_long_evidence_export_filename_'*6)+'.csv'
 rows=['event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer']
 for i in range(60):
  rows.append(f'NL{i},2026-11-29T09:{i%60:02}:00Z,PC01,192.0.2.10,198.51.100.20,{120000000 if i==0 else 1500},outbound,false')
 data={'source_type':'network','source_description':long_desc,'collector':'Collector','acquisition_method':'Export','acquired_at':'2026-11-29T10:00:00Z','authorized':'true','synthetic':'true','provenance_notes':long_prov}
 up=client.post(f'/api/cases/{cid}/evidence',data=data,files={'file':(long_fname,'\n'.join(rows).encode(),'text/csv')})
 assert up.status_code==200
 eid=up.json()['id']
 rev_long=client.get(f'/api/cases/{cid}/investigation').json()['assessment_revision']
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'inconclusive','notes':'Investigator note <detail> & summary. '*80,'assessment_revision':rev_long}).status_code==200
 client.post(f'/api/cases/{cid}/response',json={'notes':'Response note with long narrative. '*80})
 for rtype in ('summary','detailed'):
  res=client.get(f'/api/cases/{cid}/report',params={'report_type':rtype})
  assert res.status_code==200 and res.content.startswith(b'%PDF')
  assert f'AxiomDFIR_'.encode() or 'AxiomDFIR_' in res.headers['content-disposition']
 # Corrupt stored evidence and generate report -> must detect integrity failure and still produce valid PDF
 target=path(getev(eid)); target.write_bytes(b'corrupted')
 rep=client.get(f'/api/cases/{cid}/report',params={'report_type':'detailed'})
 assert rep.status_code==200 and rep.content.startswith(b'%PDF')
 assert rep.headers['x-axiom-integrity-changed']=='true'
 assert client.get(f'/api/evidence/{eid}').json()['integrity_status']=='HASH_MISMATCH'

def test_supplementary_evidence_never_double_multiplies_category():
 cid=client.post('/api/cases',json={'name':'Supplementary evidence test'}).json()['id']
 meta={'source_type':'network','source_description':'net','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T10:00:00Z','authorized':'true','synthetic':'true'}
 net1=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\nN1,2026-11-29T09:12:00Z,PC01,192.0.2.10,198.51.100.20,120000000,outbound,false\n'
 net2=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\nN2,2026-11-29T09:13:00Z,PC01,192.0.2.10,198.51.100.20,130000000,outbound,false\n'
 assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('net1.csv',net1,'text/csv')}).status_code==200
 p1=client.get(f'/api/cases/{cid}/investigation').json()['posterior']
 assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('net2.csv',net2,'text/csv')}).status_code==200
 p2=client.get(f'/api/cases/{cid}/investigation').json()['posterior']
 # Posterior must NOT multiply network likelihood twice
 assert p1==p2

def test_job_status_categorical_validation_and_review_self_consistency():
 cid=client.post('/api/cases',json={'name':'Job status test'}).json()['id']
 meta={'source_type':'file_activity','source_description':'files','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T10:00:00Z','authorized':'true','synthetic':'true'}
 bad_file=b'event_id,timestamp,username,hostname,file_name,operation,job_status\nF1,2026-11-29T09:10:00Z,backup01,PC01,records.csv,backup_completed,invalid_state\n'
 assert client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('bad.csv',bad_file,'text/csv')}).status_code==400
 # Saving review must not alter assessment_revision or mark itself stale
 demo_cid=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json()['id']
 for src in ('authentication','file_activity'): client.post(f'/api/demo/{demo_cid}/release-evidence',json={'source_type':src})
 inv_before=client.get(f'/api/cases/{demo_cid}/investigation').json()
 ev_id=client.get(f'/api/cases/{demo_cid}/evidence').json()[0]['id']
 rev=client.post(f'/api/cases/{demo_cid}/review',json={'conclusion':'account_compromise','notes':'Verified compromise','supporting_evidence_ids':[ev_id],'assessment_revision':inv_before['assessment_revision']}).json()
 inv_after=client.get(f'/api/cases/{demo_cid}/investigation').json()
 assert rev['fresh'] is True and inv_after['assessment_revision']==inv_before['assessment_revision']

def test_all_five_scenarios_end_to_end():
 expected={
  'account_compromise':('READY_FOR_REVIEW','account_compromise'),
  'insider_misuse':('READY_FOR_REVIEW','insider_misuse'),
  'authorized_backup':('QUALIFIED_REVIEW_READY','authorized_backup'),
  'incomplete_evidence':('INCONCLUSIVE',None),
  'contradictory_evidence':('INCONCLUSIVE','authorized_backup'),
 }
 for sid,(exp_status,exp_lead) in expected.items():
  case=client.post('/api/demo/load',json={'scenario_id':sid}).json(); cid=case['id']
  for src in ('authentication','file_activity'):
   if case['sources'][src]['available']:
    assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200
  inv=client.get(f'/api/cases/{cid}/investigation').json()
  assert inv['status']==exp_status and inv['leading_hypothesis']==exp_lead
  assert client.get(f'/api/cases/{cid}/report',params={'report_type':'summary'}).content.startswith(b'%PDF')
  assert client.get(f'/api/cases/{cid}/report',params={'report_type':'detailed'}).content.startswith(b'%PDF')

def test_v211_contradiction_specific_evidence_and_mandatory_revision():
 # 1. Missing or stale assessment_revision
 demo=client.post('/api/demo/load',json={'scenario_id':'authorized_backup'}).json(); cid=demo['id']
 for src in ('authentication','file_activity'):
  assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 assert inv['status']=='QUALIFIED_REVIEW_READY' and inv['leading_hypothesis']=='authorized_backup'
 evs=client.get(f'/api/cases/{cid}/evidence').json()
 auth_ev=next(e for e in evs if e['source_type']=='authentication')
 file_ev=next(e for e in evs if e['source_type']=='file_activity')
 net_ev=next(e for e in evs if e['source_type']=='network')

 # Missing revision -> 422
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'no rev'}).status_code==422
 # Stale revision -> 409
 assert client.post(f'/api/cases/{cid}/review',json={'conclusion':'authorized_backup','notes':'stale rev','assessment_revision':'deadbeef0000'}).status_code==409

 # 2. Authentication-only evidence must NOT resolve network:unexpected_network_transfer for authorized_backup
 bad_disp={
  'conclusion':'authorized_backup',
  'notes':'Attempt to explain backup using auth log only.',
  'assessment_revision':inv['assessment_revision'],
  'contradiction_dispositions':[{
   'observation_id':'network:unexpected_network_transfer',
   'status':'explained_with_supporting_evidence',
   'explanation':'Auth log shows normal service behavior only.',
   'related_evidence_ids':[auth_ev['id']],
  }],
  'supporting_evidence_ids':[auth_ev['id']],
 }
 r_bad=client.post(f'/api/cases/{cid}/review',json=bad_disp)
 assert r_bad.status_code==400

 # 3. Reviewed-but-unresolved cannot support conclusion
 unres_disp={
  'conclusion':'authorized_backup',
  'notes':'Trying to approve while unresolved.',
  'assessment_revision':inv['assessment_revision'],
  'contradiction_dispositions':[{
   'observation_id':'network:unexpected_network_transfer',
   'status':'reviewed_unresolved',
   'explanation':'Still checking transfer target.',
   'related_evidence_ids':[file_ev['id']],
  }],
  'supporting_evidence_ids':[file_ev['id']],
 }
 assert client.post(f'/api/cases/{cid}/review',json=unres_disp).status_code==400

 # 4. Proper corroborated backup finding (file_activity + network evidence) permits qualified supported review & leaves posterior untouched
 good_disp={
  'conclusion':'authorized_backup',
  'notes':'Backup completion job and authorization reference corroborate the scheduled transfer window.',
  'assessment_revision':inv['assessment_revision'],
  'contradiction_dispositions':[{
   'observation_id':'network:unexpected_network_transfer',
   'status':'explained_with_supporting_evidence',
   'explanation':'Backup log FILE-001 records completed backup job matching destination 198.51.100.20 with authorization reference.',
   'related_evidence_ids':[file_ev['id'],net_ev['id']],
  }],
  'supporting_evidence_ids':[file_ev['id'],net_ev['id']],
 }
 r_good=client.post(f'/api/cases/{cid}/review',json=good_disp)
 assert r_good.status_code==200 and r_good.json()['conclusion']=='authorized_backup'
 inv_after=client.get(f'/api/cases/{cid}/investigation').json()
 assert inv_after['posterior']==inv['posterior']

def test_v211_recovery_availability_and_active_hash_uniqueness():
 from main import getev, path
 from database import connect
 cid=client.post('/api/cases',json={'name':'Recovery availability & uniqueness'}).json()['id']
 net_bytes=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\nN1,2026-11-29T09:12:00Z,PC01,192.0.2.10,198.51.100.20,120000000,outbound,false\n'
 meta={'source_type':'network','source_description':'net','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T10:00:00Z','authorized':'true','synthetic':'true'}
 up=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('net.csv',net_bytes,'text/csv')}).json()
 eid=up['id']
 # Simultaneous/repeated active upload returns existing duplicate, single active DB row
 dup=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('net.csv',net_bytes,'text/csv')}).json()
 assert dup['duplicate'] is True
 with connect() as c:
  active_rows=c.execute("SELECT COUNT(*) n FROM evidence WHERE case_id=? AND sha256=? AND is_active=1",(cid,up['sha256'])).fetchone()['n']
  assert active_rows==1

 # Corrupt file on disk & verify
 target=path(getev(eid)); target.write_bytes(b'corrupted')
 assert client.post(f'/api/evidence/{eid}/verify').json()['integrity_status']=='HASH_MISMATCH'

 # Mark source unavailable -> recovery without confirmation fails 400
 assert client.patch(f'/api/cases/{cid}/sources',json={'network':{'available':False,'authorized':True,'cost':4}}).status_code==200
 rec_base={'collector':'analyst','recovery_method':'Re-acquisition','acquired_at':'2026-11-29T10:05:00Z'}
 rec_fail=client.post(f'/api/evidence/{eid}/recover',data=rec_base,files={'file':('net.csv',net_bytes,'text/csv')})
 assert rec_fail.status_code==400

 # Confirm source available -> recovery succeeds and updates availability
 rec_ok=client.post(f'/api/evidence/{eid}/recover',data={**rec_base,'confirm_source_available':'true'},files={'file':('net.csv',net_bytes,'text/csv')})
 assert rec_ok.status_code==200 and rec_ok.json()['recovered'] is True
 assert client.get(f'/api/cases/{cid}').json()['sources']['network']['available'] is True

 # Mark source unauthorized -> recovery blocked 400 even with confirm_source_available
 new_eid=rec_ok.json()['evidence']['id']
 path(getev(new_eid)).unlink()
 client.post(f'/api/evidence/{new_eid}/verify')
 assert client.patch(f'/api/cases/{cid}/sources',json={'network':{'available':True,'authorized':False,'cost':4}}).status_code==200
 rec_unauth=client.post(f'/api/evidence/{new_eid}/recover',data={**rec_base,'confirm_source_available':'true'},files={'file':('net.csv',net_bytes,'text/csv')})
 assert rec_unauth.status_code==400

def test_v211_selective_invalidation_and_category_infogain():
 from main import getev, path
 demo=client.post('/api/demo/load',json={'scenario_id':'account_compromise'}).json(); cid=demo['id']
 for src in ('authentication','file_activity'):
  assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200
 # Add a secondary invalid file inside already-informative network category -> network must NOT be eligible for new EIG acquisition
 sec_net=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction,expected_transfer\nN99,2026-11-29T09:19:00Z,PC01,192.0.2.10,198.51.100.20,99000,outbound,false\n'
 meta={'source_type':'network','source_description':'secondary net','collector':'analyst','acquisition_method':'export','acquired_at':'2026-11-29T10:05:00Z','authorized':'true','synthetic':'true'}
 sec_id=client.post(f'/api/cases/{cid}/evidence',data=meta,files={'file':('sec_net.csv',sec_net,'text/csv')}).json()['id']
 path(getev(sec_id)).write_bytes(b'corrupted')
 inv_bad=client.post(f'/api/cases/{cid}/investigate').json()
 assert inv_bad['source_states']['network']['informative_observation'] is True
 assert inv_bad['source_states']['network']['recommendation_eligible'] is False
 assert inv_bad['source_states']['network']['replacement_available'] is True

 # Recover secondary artifact so case has no active integrity failure before recording supported review
 assert client.post(f'/api/evidence/{sec_id}/recover',data={'collector':'analyst','recovery_method':'Restore backup','acquired_at':'2026-11-29T10:10:00Z'},files={'file':('sec_net.csv',sec_net,'text/csv')}).status_code==200
 inv=client.post(f'/api/cases/{cid}/investigate').json()
 auth_ev=next(e for e in client.get(f'/api/cases/{cid}/evidence').json() if e['source_type']=='authentication')
 rev=client.post(f'/api/cases/{cid}/review',json={'conclusion':'account_compromise','notes':'Supported review','supporting_evidence_ids':[auth_ev['id']],'assessment_revision':inv['assessment_revision']})
 assert rev.status_code==200 and rev.json()['fresh'] is True

 # Cost-only source update must preserve review freshness
 s_upd=client.patch(f'/api/cases/{cid}/sources',json={'authentication':{'cost':20},'file_activity':{'cost':15},'network':{'cost':10}})
 assert s_upd.status_code==200 and client.get(f'/api/cases/{cid}').json()['review']['fresh'] is True

 # Cost-aware ranking toggle only must preserve review freshness
 c_upd=client.patch(f'/api/cases/{cid}',json={'cost_aware':False})
 assert c_upd.status_code==200 and c_upd.json()['review']['fresh'] is True

 # Response severity + checklist update marks previous snapshot outdated (409)
 prev=client.get(f'/api/cases/{cid}/report',params={'report_type':'summary','preview':'true'})
 snap=prev.headers['x-axiom-snapshot-id']
 client.post(f'/api/cases/{cid}/response',json={'severity':'high','notes':'Escalated response'})
 assert client.get(f'/api/cases/{cid}/report',params={'report_type':'summary','snapshot_id':snap}).status_code==409

def test_v211_research_variations_and_abstention_metrics():
 # Default expanded comparison across 5 scenarios
 res_default=client.post('/api/research/compare',json={'dataset':'expanded'}).json()
 assert res_default['rule_version']=='2.1.1'
 m_v2=res_default['metrics']['adaptive_v2']
 assert m_v2['appropriate_abstentions']==3 and m_v2['unnecessary_abstentions']==0
 contra_row=next(r for r in res_default['results'] if r['scenario']=='contradictory_evidence' and r['strategy']=='adaptive_v2')
 assert contra_row['expected_sufficient'] is False and contra_row['abstention_classification']=='appropriate_abstention'

 # Genuine variation execution in memory
 r_hc=client.post('/api/research/compare',json={'variation_id':'var_high_cost_auth'}).json()
 assert r_hc['applied_variation']['variation_id']=='var_high_cost_auth'
 assert r_hc['metrics']['adaptive_v2']['estimated_cost']>0

 r_unavail=client.post('/api/research/compare',json={'variation_id':'var_auth_unavailable'}).json()
 for row in r_unavail['results']:
  assert 'authentication' not in row['collection_order']

 r_miss=client.post('/api/research/compare',json={'variation_id':'var_missing_baseline'}).json()
 v2_miss=next(r for r in r_miss['results'] if r['strategy']=='adaptive_v2')
 # Stripping baseline flags yields unknown observations -> expected_sufficient=False & appropriate_abstention
 assert v2_miss['expected_sufficient'] is False
 assert v2_miss['outcome']=='inconclusive' and v2_miss['abstention_classification']=='appropriate_abstention'

def test_freeze_disagreement_distinguished_from_model_supported():
 demo=client.post('/api/demo/load',json={'scenario_id':'insider_misuse'}).json(); cid=demo['id']
 for src in ('authentication','file_activity'):
  assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200
 inv=client.get(f'/api/cases/{cid}/investigation').json()
 assert inv['leading_hypothesis']=='insider_misuse' and inv['posterior']['account_compromise']<0.20
 ev_id=next(e['id'] for e in client.get(f'/api/cases/{cid}/evidence').json() if e['source_type']=='network')

 # Brief placeholder justification rejected (400)
 short_req={'conclusion':'account_compromise','notes':'Manual override attempt','disagreement_justification':'override','supporting_evidence_ids':[ev_id],'assessment_revision':inv['assessment_revision']}
 assert client.post(f'/api/cases/{cid}/review',json=short_req).status_code==400

 # Valid manual disagreement records clear basis, preserves posterior, and clearly labels PDF report
 valid_req={**short_req,'disagreement_justification':'Investigator notes possible credential sharing outside the observed telemetry window.'}
 rev=client.post(f'/api/cases/{cid}/review',json=valid_req)
 assert rev.status_code==200
 rj=rev.json()
 assert rj['conclusion']=='account_compromise'
 assert rj['conclusion_basis']=='manual_investigator_interpretation'
 assert rj['model_supported'] is False
 assert rj['investigator_disagreement'] is True
 assert rj['model_leading_hypothesis']=='insider_misuse'
 assert rj['selected_hypothesis_support']<0.20
 assert 'not model-supported' in rj['interpretation_limitations'].lower()
 assert client.get(f'/api/cases/{cid}/investigation').json()['posterior']==inv['posterior']

 # Model-supported review on authorized_backup marks model_supported=True
 ab=client.post('/api/demo/load',json={'scenario_id':'authorized_backup'}).json(); ab_id=ab['id']
 for src in ('authentication','file_activity'):
  assert client.post(f'/api/demo/{ab_id}/release-evidence',json={'source_type':src}).status_code==200
 ab_inv=client.get(f'/api/cases/{ab_id}/investigation').json()
 ab_evs=client.get(f'/api/cases/{ab_id}/evidence').json()
 f_id=next(e['id'] for e in ab_evs if e['source_type']=='file_activity')
 n_id=next(e['id'] for e in ab_evs if e['source_type']=='network')
 ab_rev=client.post(f'/api/cases/{ab_id}/review',json={
  'conclusion':'authorized_backup',
  'notes':'Backup schedule confirmed.',
  'supporting_evidence_ids':[f_id,n_id],
  'assessment_revision':ab_inv['assessment_revision'],
  'contradiction_dispositions':[{'observation_id':'network:unexpected_network_transfer','status':'explained_with_supporting_evidence','related_evidence_ids':[f_id,n_id],'explanation':'JOB01 matches transfer target.'}],
 })
 assert ab_rev.status_code==200
 assert ab_rev.json()['conclusion_basis']=='model_supported' and ab_rev.json()['model_supported'] is True

def test_freeze_response_precedence_all_hypotheses():
 for sid in ('account_compromise','insider_misuse','authorized_backup'):
  cid=client.post('/api/demo/load',json={'scenario_id':sid}).json()['id']
  for src in ('authentication','file_activity'):
   assert client.post(f'/api/demo/{cid}/release-evidence',json={'source_type':src}).status_code==200

  urgent=client.post(f'/api/cases/{cid}/response',json={'severity':'medium','ongoing_harm':True,'volatile_evidence_available':True})
  assert urgent.status_code==200
  u=urgent.json()
  assert u['priority']=='Urgent containment' and u['advisory_only'] is True
  joined=' '.join(u['actions']).lower()
  assert 'without delaying' in joined
  assert 'before taking disruptive' not in joined
  assert 'avoid disruptive' not in joined
  assert all(item['human_review_required'] is True for item in u['action_details'])

  calm=client.post(f'/api/cases/{cid}/response',json={'severity':'low','ongoing_harm':False,'volatile_evidence_available':False})
  assert calm.status_code==200
  cplan=calm.json()
  assert cplan['priority']=='Further investigation' and cplan['advisory_only'] is True
  if sid=='authorized_backup':
   assert 'before taking disruptive' in ' '.join(cplan['actions']).lower()

def test_freeze_workspace_consistency_conflict_409(monkeypatch):
 import main
 cid=client.post('/api/cases',json={'name':'Snapshot conflict test'}).json()['id']
 calls={'n':0}
 orig=main.getcase
 def shifting_case(c_id):
  calls['n']+=1
  obj=orig(c_id)
  obj['case_metadata']={**obj['case_metadata'],'concurrent_bump':calls['n']}
  return obj
 monkeypatch.setattr(main,'getcase',shifting_case)
 res=client.get(f'/api/cases/{cid}/workspace')
 assert res.status_code==409 and res.json()['detail']['code']=='WORKSPACE_SNAPSHOT_CONFLICT'
