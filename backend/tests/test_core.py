import math
from model import evaluate_hypotheses,entropy,information_gain,MODEL,rank_sources
from parsing import parse,observations

def test_math_and_contradiction():
 p=evaluate_hypotheses({'network':'unexpected_network_transfer','authentication':'unusual_authentication'})
 assert math.isclose(p[0],.8717948718,abs_tol=1e-9)
 p=evaluate_hypotheses({'network':'unexpected_network_transfer','authentication':'unusual_authentication','file_activity':'corroborated_backup_execution'})
 assert math.isclose(p[2],5/7,abs_tol=1e-9)
 assert math.isclose(sum(p),1)

def test_entropy_and_information_gain():
 assert entropy([1,0,0])==0
 assert math.isclose(entropy([.5,.5]),1)
 assert math.isclose(entropy([1/3]*3),math.log2(3))
 assert math.isclose(information_gain([1/3]*3,{'a':[.5,.5,.5],'b':[.5,.5,.5]})[0],0,abs_tol=1e-12)
 assert information_gain([1/3]*3,MODEL['authentication'])[0]>0
 assert rank_sources([1/3]*3,{'network':{'available':False}})==[]

def test_parser_rejects_invalid():
 import pytest
 with pytest.raises(ValueError): parse(b'bad,data\n1,2\n','network','test.csv')
 with pytest.raises(ValueError): parse(b'{bad','file_activity','test.json')
 with pytest.raises(ValueError): parse(b'','network','test.csv')


def test_network_does_not_combine_unrelated_transfers():
 def record(host,source,dest,amount,expected):
  return {'source_type':'network','details':{'event_id':host,'timestamp':'2026-11-29T09:12:00Z','hostname':host,'source_ip':source,'destination_ip':dest,'bytes':str(amount),'direction':'outbound','expected_transfer':expected}}
 records=[record('PC1','192.0.2.1','198.51.100.1',120000000,'true'),record('PC2','192.0.2.2','198.51.100.2',1000,'false')]
 assert observations(records)['network']=='unknown'

def test_csv_extra_fields_are_rejected():
 import pytest
 data=b'event_id,timestamp,hostname,source_ip,destination_ip,bytes,direction\nN1,2026-11-29T09:00:00Z,PC1,192.0.2.1,198.51.100.1,5,outbound,extra\n'
 with pytest.raises(ValueError,match='extra CSV fields'): parse(data,'network','bad.csv')

def test_expanded_and_original_datasets_are_separate():
 from pathlib import Path
 import json
 root=Path(__file__).resolve().parents[2]
 for folder in (root/'datasets').iterdir():
  if not folder.is_dir(): continue
  rows=0
  for file in folder.iterdir():
   if file.suffix in ('.csv','.json') and file.name!='manifest.json':
    source=file.stem
    rows+=len(parse(file.read_bytes(),source,file.name))
  assert 10<=rows<=30, folder.name
  assert (root/'datasets_original'/folder.name/'manifest.json').exists()

def test_single_known_login_is_not_sufficient_for_normal_baseline():
 event={'source_type':'authentication','details':{'event_id':'A1','timestamp':'2026-11-29T09:00:00Z','username':'user','hostname':'PC','source_ip':'192.0.2.1','status':'success','source_known':'true'}}
 assert observations([event])['authentication']=='unknown'

def test_backup_completion_needs_matching_job_start():
 file={'source_type':'file_activity','details':{'timestamp':'2026-11-29T09:10:00Z','hostname':'PC','file_name':'file','operation':'backup_completed','job_id':'JOB','authorization_reference':'AUTH','job_status':'success','destination_ip':'198.51.100.1'}}
 net={'source_type':'network','details':{'timestamp':'2026-11-29T09:11:00Z','hostname':'PC','source_ip':'192.0.2.1','destination_ip':'198.51.100.1','bytes':'100','direction':'outbound','expected_transfer':'true'}}
 assert observations([file,net])['file_activity']!='corroborated_backup_execution'

def test_normal_baseline_does_not_combine_different_accounts():
 first={'source_type':'authentication','details':{'event_id':'A1','timestamp':'2026-11-29T09:00:00Z','username':'alice','hostname':'PC','source_ip':'192.0.2.1','status':'success','source_known':'true'}}
 second={'source_type':'authentication','details':{**first['details'],'event_id':'A2','timestamp':'2026-11-29T09:05:00Z','username':'bob'}}
 assert observations([first,second])['authentication']=='unknown'

def test_backup_start_with_conflicting_destination_does_not_corroborate():
 complete={'source_type':'file_activity','details':{'timestamp':'2026-11-29T09:10:00Z','hostname':'PC','file_name':'file','operation':'backup_completed','job_id':'JOB','authorization_reference':'AUTH','job_status':'success','destination_ip':'198.51.100.1'}}
 start={'source_type':'file_activity','details':{**complete['details'],'timestamp':'2026-11-29T09:00:00Z','operation':'backup_started','destination_ip':'198.51.100.2'}}
 net={'source_type':'network','details':{'timestamp':'2026-11-29T09:11:00Z','hostname':'PC','source_ip':'192.0.2.1','destination_ip':'198.51.100.1','bytes':'100','direction':'outbound','expected_transfer':'true'}}
 assert observations([start,complete,net])['file_activity']!='corroborated_backup_execution'

def test_calculation_steps_reconstruct_final_posterior():
 from model import calculation_steps,HYPOTHESES
 obs={'network':'unexpected_network_transfer','authentication':'unusual_authentication'}
 steps=calculation_steps(obs)
 assert len(steps)==2
 assert math.isclose(sum(steps[0]['weighted'].values()),steps[0]['normalizer'])
 assert all(math.isclose(steps[-1]['posterior'][h],v) for h,v in zip(HYPOTHESES,evaluate_hypotheses(obs)))

def test_missing_baseline_classified_as_unknown():
 file_missing={'source_type':'file_activity','details':{'event_id':'F1','timestamp':'2026-11-29T09:08:00Z','username':'employee01','hostname':'PC01','file_name':'records.csv','operation':'read','sensitive':'true','access_type':'interactive'}}
 auth_missing={'source_type':'authentication','details':{'event_id':'A1','timestamp':'2026-11-29T09:00:00Z','username':'employee01','hostname':'PC01','source_ip':'192.0.2.10','status':'success'}}
 net_missing={'source_type':'network','details':{'event_id':'N1','timestamp':'2026-11-29T09:12:00Z','hostname':'PC01','source_ip':'192.0.2.10','destination_ip':'198.51.100.20','bytes':'120000000','direction':'outbound'}}
 obs=observations([file_missing,auth_missing,net_missing])
 assert obs['file_activity']=='unknown'
 assert obs['authentication']=='unknown'
 assert obs['network']=='unknown'
 # Conflicting network baseline flags must also yield unknown
 net_conflict={'source_type':'network','details':{**net_missing['details'],'expected_transfer':'true','expected_destination':'false'}}
 assert observations([net_conflict])['network']=='unknown'

def test_relevance_classification_and_contextual_backup():
 from main import classify_event_relevance
 scope={'target_hostname':'PC01','account':'employee01','destination_ip':'198.51.100.20','start_time':'2026-11-29T09:00:00+00:00','end_time':'2026-11-29T09:30:00+00:00'}
 events=[
  {'id':'e1','source_type':'network','timestamp_utc':'2026-11-29T09:12:00+00:00','details':{'event_id':'N1','timestamp':'2026-11-29T09:12:00Z','hostname':'PC01','source_ip':'192.0.2.10','destination_ip':'198.51.100.20','bytes':'120000000','direction':'outbound','expected_transfer':'false'}},
  # Contextual backup by backup01 on PC01 linked to transfer 198.51.100.20
  {'id':'e2','source_type':'file_activity','timestamp_utc':'2026-11-29T09:08:00+00:00','details':{'event_id':'F1','timestamp':'2026-11-29T09:08:00Z','username':'backup01','hostname':'PC01','file_name':'records.csv','operation':'backup_started','job_id':'JOB01','authorization_reference':'AUTH-123','destination_ip':'198.51.100.20'}},
  {'id':'e3','source_type':'file_activity','timestamp_utc':'2026-11-29T09:11:00+00:00','details':{'event_id':'F2','timestamp':'2026-11-29T09:11:00Z','username':'backup01','hostname':'PC01','file_name':'records.csv','operation':'backup_completed','job_id':'JOB01','authorization_reference':'AUTH-123','job_status':'success','destination_ip':'198.51.100.20'}},
  # Unrelated account sharing host & timestamp must be background
  {'id':'e4','source_type':'authentication','timestamp_utc':'2026-11-29T09:09:00+00:00','details':{'event_id':'A9','timestamp':'2026-11-29T09:09:00Z','username':'intern03','hostname':'PC01','source_ip':'192.0.2.99','status':'success','source_known':'false'}},
  # Target account on wrong host sharing timestamp must be background
  {'id':'e5','source_type':'authentication','timestamp_utc':'2026-11-29T09:09:00+00:00','details':{'event_id':'A10','timestamp':'2026-11-29T09:09:00Z','username':'employee01','hostname':'PC99','source_ip':'192.0.2.99','status':'success','source_known':'false'}},
  # Target account + host outside time window must be background
  {'id':'e6','source_type':'authentication','timestamp_utc':'2026-11-29T11:00:00+00:00','details':{'event_id':'A11','timestamp':'2026-11-29T11:00:00Z','username':'employee01','hostname':'PC01','source_ip':'192.0.2.99','status':'success','source_known':'false'}},
  # Unrelated interactive file read on PC01 at same time must be background
  {'id':'e7','source_type':'file_activity','timestamp_utc':'2026-11-29T09:10:00+00:00','details':{'event_id':'F9','timestamp':'2026-11-29T09:10:00Z','username':'intern03','hostname':'PC01','file_name':'notes.txt','operation':'read','sensitive':'true','access_type':'interactive','expected_activity':'false'}},
 ]
 classified={e['id']:e for e in classify_event_relevance(events,scope)}
 assert classified['e1']['relevance_level']=='directly_relevant'
 assert classified['e2']['relevance_level']=='contextually_relevant'
 assert classified['e3']['relevance_level']=='contextually_relevant'
 assert all(classified[k]['relevance_level']=='background' for k in ('e4','e5','e6','e7'))
 assert all(classified[k]['relevance_explanation'] for k in classified)
 relevant=[e for e in classified.values() if e['relevance_level']!='background']
 obs=observations(relevant)
 assert obs['file_activity']=='corroborated_backup_execution'
 assert 'authentication' not in obs
