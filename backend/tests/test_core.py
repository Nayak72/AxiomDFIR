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
